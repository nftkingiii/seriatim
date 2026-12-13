"""Fixed, hash-seeded split of MultiHop-RAG into a tuning slice and a held-out set.

MultiHop-RAG ships one evaluation set with no train/test split. We assign each
query by a hash of its text and a fixed seed, so anyone can rebuild the same
split, and we tune only on the `tune` slice. The held-out set runs once, at the
`prereg` tag.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from seriatim.data import queries

SEED = "seriatim-2026-12-13"
TUNE_FRACTION = 0.08
OUT = Path("data/split.json")


def bucket(query: str) -> str:
    h = int(hashlib.sha256(f"{SEED}|{query}".encode()).hexdigest()[:8], 16)
    return "tune" if h / 0xFFFFFFFF < TUNE_FRACTION else "heldout"


def build() -> dict:
    rows = []
    for i, q in enumerate(queries()):
        rows.append({"id": i, "split": bucket(q["query"]), "type": q["question_type"]})
    counts = Counter((r["split"], r["type"]) for r in rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"seed": SEED, "tune_fraction": TUNE_FRACTION, "rows": rows}, indent=0))
    return dict(sorted(counts.items()))


if __name__ == "__main__":
    for k, v in build().items():
        print(k, v)
