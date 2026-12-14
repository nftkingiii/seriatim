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
    return {
        "file": path.name,
        "accuracy": acc,
        "usd_per_question": round(st.mean(r["usd"] for r in rows), 6),
        "latency_seconds_p50": round(st.median(lat), 3),
        "latency_seconds_p95": round(sorted(lat)[int(0.95 * (len(lat) - 1))], 3),
        "retrieval_seconds_p50": round(st.median(r["retrieval_seconds"] for r in rows), 3),
        "graph_fallback_rate": round(sum(r.get("fallback", False) for r in rows) / len(rows), 4),
    }


if __name__ == "__main__":
    for p in sys.argv[1:] or sorted(Path("results/runs").glob("*.jsonl")):
        print(json.dumps(score(Path(p)), indent=1))
