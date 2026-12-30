from __future__ import annotations

import asyncio
from collections import defaultdict


class MemorySubscription:
    def __init__(self, bus: "MemoryBus", topic: str):
        self._bus = bus
        self._topic = topic
        self.queue: asyncio.Queue[dict] = asyncio.Queue()

    async def get(self) -> dict:
        return await self.queue.get()

    def close(self) -> None:
        self._bus._subscriptions[self._topic].discard(self)


class MemoryBus:
    def __init__(self) -> None:
        self._subscriptions: dict[str, set[MemorySubscription]] = defaultdict(set)

    async def publish(self, topic: str, payload: dict) -> None:
        for subscription in list(self._subscriptions[topic]):
            subscription.queue.put_nowait(payload)

    def subscribe(self, topic: str) -> MemorySubscription:
        subscription = MemorySubscription(self, topic)
        self._subscriptions[topic].add(subscription)
        return subscription
