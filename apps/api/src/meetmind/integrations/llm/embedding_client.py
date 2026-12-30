from __future__ import annotations

import zlib

import httpx

from meetmind.common.text import fold

_DEMO_SIZE = 64


class OpenAICompatEmbedder:
    """Any server that speaks /v1/embeddings."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_s: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.model = model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = client or httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.post("/embeddings", json={"model": self.model, "input": texts})
        response.raise_for_status()
        return [item["embedding"] for item in sorted(response.json()["data"], key=lambda item: item["index"])]


class DemoEmbedder:
    """Counts words into buckets, so the product and its tests run without a model."""

    model = "demo"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * _DEMO_SIZE
            for word in fold(text).split():
                vector[zlib.crc32(word.encode()) % _DEMO_SIZE] += 1.0
            vectors.append(vector)
        return vectors
