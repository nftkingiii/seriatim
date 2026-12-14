"""Ingest MultiHop-RAG articles: one dated source per article.

usage: python -m seriatim.ingest --namespace pilot --limit 3
"""

from __future__ import annotations

import argparse
import asyncio
import time

from seriatim import budget
from seriatim.data import corpus
from seriatim.graph import open_graph


def article_text(a: dict) -> str:
    return f"{a['title']}\nSource: {a['source']}. Published: {a['published_at']}. By {a.get('author') or 'unknown'}.\n\n{a['body']}"


async def main(namespace: str, limit: int | None, offset: int) -> None:
    budget.install(tag=f"ingest:{namespace}")
    articles = corpus()[offset:]
    if limit:
        articles = articles[:limit]
    async with open_graph(namespace) as graph:
        for i, a in enumerate(articles, 1):
            t0 = time.time()
            try:
                result = await graph.insert.text(article_text(a), source_id=a["url"], event_time=a["published_at"])
            except budget.BudgetExceeded as exc:
                print("STOP:", exc)
                break
            counts = {k: len(v) for k, v in result.model_dump().items() if isinstance(v, list)}
            for w in result.warnings:
                print("   warn:", w.code, "|", str(w.message)[:140])
            print(f"[{i}/{len(articles)}] {a['source']} | {a['title'][:60]} | {time.time()-t0:.1f}s | {counts}")
    print(budget.summary(tag=f"ingest:{namespace}"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", default="news")
    p.add_argument("--limit", type=int)
    p.add_argument("--offset", type=int, default=0)
    a = p.parse_args()
    asyncio.run(main(a.namespace, a.limit, a.offset))
