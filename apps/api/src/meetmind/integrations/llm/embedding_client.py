from __future__ import annotations

import zlib

import httpx

from meetmind.common.text import fold

_DEMO_SIZE = 64


class OpenAICompatEmbedder:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_s: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ):
        self.model = model
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if client is None:
            client = httpx.AsyncClient(base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s)
        self._client = client

    async def embed(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.post("/embeddings", json={"model": self.model, "input": texts})
        response.raise_for_status()
        items = response.json()["data"]
        ordered_items = sorted(items, key=_index_of)
        return [item["embedding"] for item in ordered_items]


class DemoEmbedder:
    model = "demo"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for text in texts:
            vector = [0.0] * _DEMO_SIZE
            for word in fold(text).split():
                position = zlib.crc32(word.encode()) % _DEMO_SIZE
                vector[position] += 1.0
            vectors.append(vector)
        return vectors


def _index_of(item: dict) -> int:
    return item["index"]
