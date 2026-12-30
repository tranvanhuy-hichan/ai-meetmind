from __future__ import annotations

from typing import Protocol


class Embedder(Protocol):
    """Turns sentences into vectors that lie close together when they mean the same."""

    model: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...
