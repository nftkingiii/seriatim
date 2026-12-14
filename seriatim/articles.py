"""Article text and the shared retrieval windows. Both arms read exactly these windows."""

from __future__ import annotations

import re
from functools import lru_cache

from seriatim.data import corpus

WINDOW_WORDS = 120
STRIDE_WORDS = 100


def header(a: dict) -> str:
    return f"[{a['source']}, {a['published_at'][:10]}] {a['title']}"


def article_text(a: dict) -> str:
    return f"{a['title']}\nSource: {a['source']}. Published: {a['published_at']}. By {a.get('author') or 'unknown'}.\n\n{a['body']}"


@lru_cache(maxsize=1)
def windows() -> list[dict]:
    """Overlapping ~120-word windows of every article body, each with the article's header."""
    out = []
    for a in corpus():
        words = re.sub(r"\s+", " ", a["body"]).strip().split(" ")
        for start in range(0, max(len(words) - 20, 1), STRIDE_WORDS):
            chunk = " ".join(words[start : start + WINDOW_WORDS])
            out.append({"id": len(out), "url": a["url"], "text": f"{header(a)}\n{chunk}"})
    return out


@lru_cache(maxsize=1)
def by_url() -> dict[str, dict]:
    return {a["url"]: a for a in corpus()}
