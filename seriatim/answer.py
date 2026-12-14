"""Answer a question from a context with Claude Haiku 5.5, metered.

The benchmark uses MultiHop-RAG's own prompt (qa_llama.py) word for word.
"""

from __future__ import annotations

import os
import time

from dotenv import load_dotenv

from seriatim import budget
from seriatim.graph import MODEL

BENCH_PREFIX = (
    "Below is a question followed by some context from different sources. "
    "Please answer the question based on the context. The answer to the "
    "question is a word or entity. If the provided information is "
    "insufficient to answer the question, respond 'Insufficient Information'. "
    "Answer directly without explanation."
)


def bench_prompt(q: str, context: str) -> str:
    return f"{BENCH_PREFIX}\n\nQuestion: {q}\n\nContext:\n\n{context}"


async def ask(prompt: str, tag: str, max_tokens: int = 48) -> dict:
    import litellm

    load_dotenv(".env", override=True)
    budget.install(tag=tag)
    t0 = time.time()
    r = await litellm.acompletion(
        model=f"anthropic/{MODEL}",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        api_key=os.environ.get("ANTHROPIC_API_KEY"),
    )
    text = (r.choices[0].message.content or "").strip()
    u = r.usage
    p_in, p_out = budget.PRICES[MODEL]
    return {
        "answer": text,
        "llm_seconds": round(time.time() - t0, 3),
        "tokens_in": u.prompt_tokens,
        "tokens_out": u.completion_tokens,
        "usd": u.prompt_tokens * p_in / 1e6 + u.completion_tokens * p_out / 1e6,
    }
