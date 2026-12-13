"""Download MultiHop-RAG at a pinned revision and verify it."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx

DATASET = "yixuantt/MultiHopRAG"
REVISION = "71ac0d0bd1f951d2d6b70311f7d2ae404e1ffa82"
FILES = ("corpus.json", "MultiHopRAG.json")
RAW = Path("data/raw")


def download() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        path = RAW / name
        if not path.exists():
            url = f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{name}"
            with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
                r.raise_for_status()
                path.write_bytes(r.read())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        print(f"{name}: {path.stat().st_size} bytes sha256:{digest}")


def corpus() -> list[dict]:
    return json.loads((RAW / "corpus.json").read_text(encoding="utf-8"))


def queries() -> list[dict]:
    return json.loads((RAW / "MultiHopRAG.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    download()
    c, q = corpus(), queries()
    print(f"articles={len(c)} queries={len(q)}")
    print("corpus keys:", sorted(c[0].keys()))
    print("query keys:", sorted(q[0].keys()))
