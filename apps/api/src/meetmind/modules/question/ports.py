from __future__ import annotations

from typing import Protocol


class Embedder(Protocol):
    """Turns sentences into vectors that lie close together when they mean the same."""

    model: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class VectorRepository(Protocol):
    """The vectors of the sentences of a meeting, so each is computed once."""

    async def load(self, meeting_id: str, model: str) -> dict[str, list[float]]: ...

    async def save(self, meeting_id: str, model: str, vectors: dict[str, list[float]]) -> None: ...
