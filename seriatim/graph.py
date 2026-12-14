"""Open the Seriatim graph on HydraDB with the news schema and Claude Haiku 5.5."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr
from selfgraph import HydraDBStore, LLMConfig, SelfGraph

from seriatim.schema import SCHEMA

MODEL = "claude-haiku-5-5"


def open_graph(namespace: str = "news") -> SelfGraph:
    token = Path(".hydradb/auth-token").read_text().strip()
    store = HydraDBStore("bolt://127.0.0.1:7687", auth=("seriatim", token))
    load_dotenv(".env", override=True)  # the project key wins over any key in the shell
    key = os.environ.get("ANTHROPIC_API_KEY")
    llm = LLMConfig(provider="anthropic", model=MODEL, concurrency=4, api_key=SecretStr(key) if key else None)
    return SelfGraph(store=store, namespace=namespace, schema=SCHEMA, llm=llm, contradiction="supersede")
