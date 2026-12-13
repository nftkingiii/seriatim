"""Smoke test: SelfGraph writes and reads dated facts through HydraDB (no LLM)."""

import asyncio
from pathlib import Path

from selfgraph import HydraDBStore, SelfGraph


async def main() -> None:
    token = Path(".hydradb/auth-token").read_text().strip()
    store = HydraDBStore("bolt://127.0.0.1:7687", auth=("seriatim", token))
    async with SelfGraph(store=store, namespace="smoke") as graph:
        await graph.insert.text(
            "Sam Altman returned as CEO of OpenAI.", source_id="smoke-a", event_time="2023-11-22"
        )
        result = await graph.retrieve("who is CEO of OpenAI")
        print("reason:", result.reason)
        print(result.context[:400])


asyncio.run(main())
