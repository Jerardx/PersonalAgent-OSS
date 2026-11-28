"""OpenAI embeddings for memory (text-embedding-3-large @ 1024 dims, L2-normalized).

The API key comes from config.db (admin Settings) or the OPENAI_API_KEY env.
Without a key, callers fall back to FTS-only memory.
"""

from __future__ import annotations

import math
import os

from .store import get_setting

MODEL = "text-embedding-3-large"
DIM = 1024


def api_key() -> str:
    return get_setting("openai_api_key") or os.environ.get("OPENAI_API_KEY", "")


def have_key() -> bool:
    return bool(api_key())


def _l2(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def embed(texts: list[str]) -> list[list[float]]:
    key = api_key()
    if not key:
        raise RuntimeError("OpenAI API key not configured")
    from openai import OpenAI

    client = OpenAI(api_key=key)
    resp = client.embeddings.create(model=MODEL, input=texts, dimensions=DIM)
    return [_l2(d.embedding) for d in resp.data]


def embed_one(text: str) -> list[float]:
    return embed([text])[0]
