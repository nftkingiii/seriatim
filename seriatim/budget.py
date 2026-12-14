"""Hard spend meter for every LLM call SelfGraph or Seriatim makes.

We patch litellm.acompletion (SelfGraph imports it lazily, so the patch is in
place before its first call). The wrapper:
- refuses any call once the ledger reaches the cap,
- drops `temperature` (Claude Haiku 5.5 rejects non-default sampling values),
- turns thinking off so output tokens stay small,
- appends one line per call to data/cache/spend.jsonl with tokens and USD.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

LEDGER = Path("data/cache/spend.jsonl")
# USD per million tokens, Anthropic first-party rates (prompts up to 100K tokens).
PRICES = {"claude-haiku-5-5": (0.10, 0.50)}
CAP_USD = float(os.environ.get("SERIATIM_CAP_USD", "3.30"))

_lock = threading.Lock()
_spent: float | None = None


class BudgetExceeded(RuntimeError):
    pass


def spent() -> float:
    global _spent
    if _spent is None:
        total = 0.0
        if LEDGER.exists():
            for line in LEDGER.read_text().splitlines():
                if line.strip():
                    total += json.loads(line)["usd"]
        _spent = total
    return _spent


def _price(model: str) -> tuple[float, float]:
    name = model.split("/")[-1]
    if name not in PRICES:
        raise BudgetExceeded(f"no price on file for {name}; refusing the call")
    return PRICES[name]


def record(model: str, tokens_in: int, tokens_out: int, tag: str) -> float:
    global _spent
    p_in, p_out = _price(model)
    usd = tokens_in * p_in / 1e6 + tokens_out * p_out / 1e6
    with _lock:
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with LEDGER.open("a") as f:
            f.write(json.dumps({"t": time.time(), "model": model, "in": tokens_in, "out": tokens_out, "usd": usd, "tag": tag}) + "\n")
        _spent = spent() + usd
    return usd


TAG = {"value": "untagged"}


def install(tag: str) -> None:
    """Patch litellm once. Call before any SelfGraph LLM use."""
    import litellm

    TAG["value"] = tag
    if getattr(litellm.acompletion, "_seriatim", False):
        return
    original = litellm.acompletion

    async def metered(*args, **kwargs):
        model = kwargs.get("model", "")
        _price(model)
        if spent() >= CAP_USD:
            raise BudgetExceeded(f"spend cap reached: ${spent():.4f} of ${CAP_USD:.2f}")
        kwargs.pop("temperature", None)
        kwargs["thinking"] = {"type": "disabled"}
        response = await original(*args, **kwargs)
        usage = getattr(response, "usage", None)
        if usage is not None:
            record(model, usage.prompt_tokens or 0, usage.completion_tokens or 0, TAG["value"])
        return response

    metered._seriatim = True
    litellm.acompletion = metered


def summary(tag: str | None = None) -> dict:
    rows = [json.loads(l) for l in LEDGER.read_text().splitlines()] if LEDGER.exists() else []
    if tag:
        rows = [r for r in rows if r["tag"] == tag]
    return {
        "calls": len(rows),
        "in": sum(r["in"] for r in rows),
        "out": sum(r["out"] for r in rows),
        "usd": round(sum(r["usd"] for r in rows), 4),
        "total_usd_all_tags": round(spent(), 4),
        "cap_usd": CAP_USD,
    }
