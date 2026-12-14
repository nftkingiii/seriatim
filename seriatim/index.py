"""Which entities and relations each article produced, read from the graph (no LLM).

Built from relation evidence (every relation records the source it came from)
plus the per-article log the ingest writes.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from pathlib import Path

from seriatim.graph import open_graph

OUT = Path("data/cache/article_index.json")
MENTIONS = Path("data/cache/mentions.jsonl")


async def build(namespace: str = "news") -> dict:
    ents: dict[str, set] = defaultdict(set)
    rels: dict[str, set] = defaultdict(set)
    async with open_graph(namespace) as g:
        cursor = None
        n = 0
        while True:
            page = await g.relations.list(cursor=cursor, limit=200, include_invalidated=True)
            for r in page.items:
                ev = await g.relations.evidence(r.id, limit=50)
                for e in ev.items:
                    url = e.source_id
                    rels[url].add((r.from_entity, r.type, r.to_entity, r.id))
                    ents[url].update({r.from_entity, r.to_entity})
                n += 1
            cursor = page.next_cursor
            if not cursor:
                break
    if MENTIONS.exists():
        for line in MENTIONS.read_text().splitlines():
            row = json.loads(line)
            ents[row["url"]].update(row["entities"])
    index = {url: {"entities": sorted(ents[url]), "relations": sorted(rels[url])} for url in set(ents) | set(rels)}
    OUT.write_text(json.dumps(index))
    print(f"relations read: {n}; articles indexed: {len(index)}")
    return index


if __name__ == "__main__":
    asyncio.run(build())
