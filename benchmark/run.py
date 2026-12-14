"""Run one arm over one split. Resumable: finished queries are skipped.

usage: python benchmark/run.py --arm graph --split tune [--limit N]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from seriatim import budget  # noqa: E402
from seriatim.answer import ask, bench_prompt  # noqa: E402
from seriatim.data import queries  # noqa: E402
from seriatim.graph import open_graph  # noqa: E402
from seriatim.retrieve import graph_context, vector_context  # noqa: E402

RUNS = Path("results/runs")


async def main(arm: str, split: str, limit: int | None) -> None:
    rows = json.loads(Path("data/split.json").read_text())["rows"]
    ids = [r["id"] for r in rows if r["split"] == split]
    qs = queries()
    out = RUNS / f"{arm}-{split}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["id"] for l in out.read_text().splitlines()} if out.exists() else set()
    todo = [i for i in ids if i not in done][: limit or None]
    print(f"{arm}/{split}: {len(todo)} to run, {len(done)} done")
    graph = open_graph("news") if arm == "graph" else None
    if graph:
        await graph.__aenter__()
    try:
        for n, i in enumerate(todo, 1):
            q = qs[i]["query"]  # only the question text is read at inference time
            t0 = time.time()
            ctx = await graph_context(graph, q) if arm == "graph" else vector_context(q)
            t_ret = time.time() - t0
            try:
                res = await ask(bench_prompt(q, ctx["context"]), tag=f"bench:{arm}:{split}")
            except budget.BudgetExceeded as exc:
                print("STOP:", exc)
                break
            row = {"id": i, "arm": arm, "query": q, "model_answer": res["answer"], "retrieval_seconds": round(t_ret, 3),
                   **{k: res[k] for k in ("llm_seconds", "tokens_in", "tokens_out", "usd")},
                   "articles": ctx["articles"], "fallback": ctx.get("fallback", False), "seeds": ctx.get("seeds", [])}
            with out.open("a") as f:
                f.write(json.dumps(row) + "\n")
            if n % 25 == 0:
                print(f"  {n}/{len(todo)} spent ${budget.spent():.3f}")
    finally:
        if graph:
            await graph.__aexit__(None, None, None)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=["graph", "vector"], required=True)
    p.add_argument("--split", choices=["tune", "heldout"], required=True)
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    asyncio.run(main(a.arm, a.split, a.limit))
