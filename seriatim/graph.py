"""Open the Seriatim graph on HydraDB with the news schema and Claude Haiku 5.5."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr
from selfgraph import HydraDBStore, LLMConfig, SelfGraph

from seriatim.schema import SCHEMA

MODEL = "claude-haiku-5-5"
CHUNK_TOKENS = int(os.environ.get("SERIATIM_CHUNK_TOKENS", "1024"))
# News needs entities and relations; preferences and decisions are agent-memory passes.
LLM_TASKS = {"preferences": {"enabled": False}, "decisions": {"enabled": False}}


def _set_chunk_size(max_tokens: int) -> None:
    """insert.text always chunks at 512 tokens. Use one size for extraction and for the stored,
    citable passages, so evidence chunk ids still point at the text they came from."""
    from selfgraph import provenance
    from selfgraph.extraction import chunking, extractor

    def chunk_by(text, mode):
        if mode == "markdown":
            return chunking.chunk_markdown(text, max_tokens=max_tokens)
        return chunking.chunk_text(text, max_tokens=max_tokens)

    extractor.chunk_by = chunk_by
    provenance.chunk_by = chunk_by


def open_graph(namespace: str = "news") -> SelfGraph:
    token = Path(".hydradb/auth-token").read_text().strip()
    store = HydraDBStore("bolt://127.0.0.1:7687", auth=("seriatim", token))
    _set_chunk_size(CHUNK_TOKENS)
    load_dotenv(".env", override=True)  # the project key wins over any key in the shell
    key = os.environ.get("ANTHROPIC_API_KEY")
    llm = LLMConfig(provider="anthropic", model=MODEL, concurrency=4, api_key=SecretStr(key) if key else None)
    return SelfGraph(store=store, namespace=namespace, schema=SCHEMA, llm=llm, llm_tasks=LLM_TASKS, contradiction="supersede")
