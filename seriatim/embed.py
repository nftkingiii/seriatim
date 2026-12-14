"""Local embeddings (bge-small-en-v1.5, ONNX) for the shared windows. No API cost."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import numpy as np

from seriatim.articles import windows

MODEL = "BAAI/bge-small-en-v1.5"
CACHE = Path("data/cache/window_vectors.npy")


@lru_cache(maxsize=1)
def model():
    from fastembed import TextEmbedding

    return TextEmbedding(MODEL, cache_dir=os.environ.get("FASTEMBED_CACHE", "data/models"))


@lru_cache(maxsize=1)
def matrix() -> np.ndarray:
    if CACHE.exists():
        m = np.load(CACHE)
        if len(m) == len(windows()):
            return m
    vecs = np.array(list(model().embed([w["text"] for w in windows()], batch_size=64)), dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.save(CACHE, vecs)
    return vecs


def query_vector(q: str) -> np.ndarray:
    v = np.array(next(iter(model().query_embed([q]))), dtype=np.float32)
    return v / np.linalg.norm(v)


def similarities(q: str) -> np.ndarray:
    return matrix() @ query_vector(q)


if __name__ == "__main__":
    print("windows", len(windows()), "matrix", matrix().shape)
