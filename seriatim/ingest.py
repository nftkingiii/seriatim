"""Ingest MultiHop-RAG articles: one dated source per article.

usage: python -m seriatim.ingest --namespace pilot --limit 3
"""

from __future__ import annotations

import argparse
import json
import asyncio
import time
from pathlib import Path

from selfgraph.ids import entity_id

from seriatim import budget
from seriatim.data import corpus
from seriatim.graph import open_graph
from seriatim.schema import INSTRUCTIONS

DONE = Path("data/cache/ingested.txt")
MENTIONS = Path("data/cache/mentions.jsonl")
BUG_LOG = Path("data/cache/supersede_bug.jsonl")


def done_urls() -> set[str]:
    return set(DONE.read_text().split("\n")) if DONE.exists() else set()


def article_facts(a: dict) -> dict:
    """Outlet, author and date as facts: deterministic, no LLM."""
    title = a["title"][:180]
    ents = [{"type": "Article", "name": title, "properties": {"url": a["url"], "category": a["category"], "published_at": a["published_at"]}},
            {"type": "Outlet", "name": a["source"]}]
    rels = [{"from_entity": entity_id("Outlet", a["source"]), "type": "PUBLISHED", "to_entity": entity_id("Article", title)}]
    author = (a.get("author") or "").strip()
    if author and author.lower() not in {"unknown", "none"}:
        ents.append({"type": "Person", "name": author})
        rels.append({"from_entity": entity_id("Person", author), "type": "WROTE", "to_entity": entity_id("Article", title)})
    return {"entities": ents, "relations": rels}


def article_text(a: dict) -> str:
    return f"{a['title']}\nSource: {a['source']}. Published: {a['published_at']}. By {a.get('author') or 'unknown'}.\n\n{a['body']}"


async def main(namespace: str, limit: int | None, offset: int) -> None:
    budget.install(tag=f"ingest:{namespace}")
    articles = corpus()[offset:]
    if limit:
        articles = articles[:limit]
    already = done_urls() if namespace == "news" else set()
    articles = [a for a in articles if a["url"] not in already]
    print(f"to ingest: {len(articles)} (skipping {len(already)} done)")
    async with open_graph(namespace) as graph:
        for i, a in enumerate(articles, 1):
            t0 = time.time()
            try:
                try:
                    result = await graph.insert.text(article_text(a), source_id=a["url"], event_time=a["published_at"], instructions=INSTRUCTIONS)
                except TypeError as exc:
                    # SelfGraph bug: superseding a max_count relation compares a datetime with an int and the
                    # write rolls back. Log it for the upstream report, then write this article without supersede.
                    with BUG_LOG.open("a") as f:
                        f.write(json.dumps({"url": a["url"], "error": repr(exc)}) + "\n")
                    result = await graph.insert.text(article_text(a), source_id=a["url"], event_time=a["published_at"],
                                                     instructions=INSTRUCTIONS, contradiction="warn")
                await graph.insert.facts(article_facts(a), event_time=a["published_at"])
            except budget.BudgetExceeded as exc:
                print("STOP:", exc)
                break
            counts = {k: len(v) for k, v in result.model_dump().items() if isinstance(v, list)}
            for w in result.warnings:
                print("   warn:", w.code, "|", str(w.message)[:140])
            if namespace == "news":
                row = {
                    "url": a["url"],
                    "entities": sorted({e.id for e in result.entities}),
                    "relations": sorted({(r.from_entity, r.type, r.to_entity) for r in result.relations}),
                }
                with MENTIONS.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                with DONE.open("a") as f:
                    f.write(a["url"] + "\n")
            print(f"[{i}/{len(articles)}] {a['source']} | {a['title'][:60]} | {time.time()-t0:.1f}s | {counts}")
    print(budget.summary(tag=f"ingest:{namespace}"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", default="news")
    p.add_argument("--limit", type=int)
    p.add_argument("--offset", type=int, default=0)
    a = p.parse_args()
    asyncio.run(main(a.namespace, a.limit, a.offset))
