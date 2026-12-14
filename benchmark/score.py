"""Score runs with MultiHop-RAG's official metric and a strict exact match.

official: a prediction counts if it shares any word with the gold answer
          (qa_evaluate.py, has_intersection), as published.
strict:   normalized prediction equals normalized gold answer.
"""

from __future__ import annotations

import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from seriatim.data import queries  # noqa: E402


def official(pred: str, gold: str) -> bool:
    m = re.search(r'The answer to the question is "(.*?)"', pred)
    pred = m.group(1) if m else pred
    return bool(set(pred.lower().split()) & set(gold.lower().split()))


def norm(s: str) -> str:
    s = s.lower().strip().strip(".").strip('"').strip()
    s = re.sub(r"^(the answer is|answer:)\s*", "", s)
    return re.sub(r"[^a-z0-9 ]", "", s).strip()


def strict(pred: str, gold: str) -> bool:
    return norm(pred) == norm(gold)


def score(path: Path) -> dict:
    qs = queries()
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    by = defaultdict(lambda: {"n": 0, "official": 0, "strict": 0})
    for r in rows:
        q = qs[r["id"]]  # gold answers and types are read only here, after answering
        for key in ("all", q["question_type"]):
            by[key]["n"] += 1
            by[key]["official"] += official(r["model_answer"], q["answer"])
            by[key]["strict"] += strict(r["model_answer"], q["answer"])
    acc = {k: {"n": v["n"], "official": round(v["official"] / v["n"], 4), "strict": round(v["strict"] / v["n"], 4)} for k, v in by.items()}
    lat = [r["retrieval_seconds"] + r["llm_seconds"] for r in rows]
    # retrieval quality: share of the gold evidence articles that reached the context (questions with evidence only)
    recall, full = [], []
    for r in rows:
        ev = {e["url"] for e in qs[r["id"]]["evidence_list"]}
        if ev:
            got = len(ev & set(r["articles"])) / len(ev)
            recall.append(got)
            full.append(got == 1)
    return {
        "file": path.name,
        "accuracy": acc,
        "usd_per_question": round(st.mean(r["usd"] for r in rows), 6),
        "latency_seconds_p50": round(st.median(lat), 3),
        "latency_seconds_p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 3),
        "retrieval_seconds_p50": round(st.median(r["retrieval_seconds"] for r in rows), 3),
        "evidence_recall": round(st.mean(recall), 4),
        "evidence_complete": round(st.mean(full), 4),
        "graph_fallback_rate": round(sum(r.get("fallback", False) for r in rows) / len(rows), 4),
    }


def summary(split: str) -> dict:
    """Combine both arms on one split into results/summary.json, the file the app's Benchmark tab reads."""
    import subprocess

    from seriatim.graph import MODEL

    g, v = (score(Path(f"results/runs/{arm}-{split}.jsonl")) for arm in ("graph", "vector"))
    arm = lambda s: {"accuracy": s["accuracy"]["all"]["official"], "exact": s["accuracy"]["all"]["strict"],
                     "usd_per_q": s["usd_per_question"], "latency_p50": s["latency_seconds_p50"],
                     "latency_p95": s["latency_seconds_p95"], "retrieval_p50": s["retrieval_seconds_p50"],
                     "evidence_recall": s["evidence_recall"], "evidence_complete": s["evidence_complete"]}
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    if not commit and Path("REVISION").exists():
        commit = Path("REVISION").read_text().strip()
    out = {
        "split": split, "n": g["accuracy"]["all"]["n"], "model": MODEL, "commit": commit,
        "arms": {"graph": {**arm(g), "fallback_rate": g["graph_fallback_rate"]}, "vector": arm(v)},
        "by_type": {t: {"n": g["accuracy"][t]["n"], "graph": g["accuracy"][t]["official"], "vector": v["accuracy"][t]["official"],
                        "graph_strict": g["accuracy"][t]["strict"], "vector_strict": v["accuracy"][t]["strict"]}
                    for t in sorted(g["accuracy"]) if t != "all"},
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/summary.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--summary":
        print(json.dumps(summary(sys.argv[2]), indent=1))
    else:
        for p in sys.argv[1:] or sorted(Path("results/runs").glob("*.jsonl")):
            print(json.dumps(score(Path(p)), indent=1))
