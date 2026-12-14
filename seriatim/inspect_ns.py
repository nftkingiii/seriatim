"""Print a sample of relations in a namespace (no LLM calls)."""

import asyncio
import sys

from seriatim.graph import open_graph


async def main(ns: str) -> None:
    async with open_graph(ns) as g:
        page = await g.relations.list(limit=40)
        items = getattr(page, "items", page)
        for r in items:
            d = r.model_dump() if hasattr(r, "model_dump") else r
            print(d.get("from_entity"), "-[", d.get("type"), "]->", d.get("to_entity"), "|", (d.get("event_time") or "")[:10] if isinstance(d.get("event_time"), str) else d.get("event_time"))


asyncio.run(main(sys.argv[1]))
