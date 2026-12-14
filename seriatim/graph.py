"""Open the Seriatim graph on HydraDB with the news schema and Claude Haiku 5.5."""

from __future__ import annotations

from pathlib import Path

from selfgraph import HydraDBStore, LLMConfig, SelfGraph

from seriatim.schema import SCHEMA

MODEL = "claude-haiku-5-5"


def open_graph(namespace: str = "news") -> SelfGraph:
    token = Path(".hydradb/auth-token").read_text().strip()
    store = HydraDBStore("bolt://127.0.0.1:7687", auth=("seriatim", token))
    llm = LLMConfig(provider="anthropic", model=MODEL, concurrency=4)
    return SelfGraph(store=store, namespace=namespace, schema=SCHEMA, llm=llm, contradiction="supersede")
