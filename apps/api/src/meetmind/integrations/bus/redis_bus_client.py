from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

from redis.asyncio import Redis
from redis.exceptions import RedisError

from meetmind.integrations.bus.memory_bus_client import MemoryBus, MemorySubscription

log = logging.getLogger(__name__)

_CHANNEL_PREFIX = "meetmind:events:"
_RETRY_S = 1.0


class RedisBus:
    """Pub/sub between API processes.

    Every process receives every event through one connection and hands it to its own subscribers. A process hears its
    own events the same way, so all readers see the events of a meeting in the same order."""

    def __init__(self, redis: Redis):
        self._redis = redis
        self._local = MemoryBus()
        self._listening = asyncio.Event()
        self._reader: asyncio.Task | None = None

    async def start(self) -> None:
        self._reader = asyncio.create_task(self._read())
        await asyncio.wait_for(self._listening.wait(), timeout=10)

    async def close(self) -> None:
        if self._reader is None:
            return
        self._reader.cancel()
        await asyncio.gather(self._reader, return_exceptions=True)

    async def publish(self, topic: str, payload: dict) -> None:
        try:
            await self._redis.publish(_CHANNEL_PREFIX + topic, json.dumps(payload, default=_encode))
        except (RedisError, OSError):
            log.warning("Redis is unreachable: event %s only reaches clients of this process", payload.get("type"))
            await self._local.publish(topic, payload)

    def subscribe(self, topic: str) -> MemorySubscription:
        return self._local.subscribe(topic)

    async def _read(self) -> None:
        while True:
            try:
                async with self._redis.pubsub() as pubsub:
                    await pubsub.psubscribe(_CHANNEL_PREFIX + "*")
                    async for message in pubsub.listen():
                        await self._receive(message)
            except (RedisError, OSError):
                log.warning("lost the Redis event stream, reconnecting")
            await asyncio.sleep(_RETRY_S)

    async def _receive(self, message: dict) -> None:
        if message["type"] == "psubscribe":
            self._listening.set()
            return
        if message["type"] == "pmessage":
            topic = message["channel"].removeprefix(_CHANNEL_PREFIX)
            await self._local.publish(topic, json.loads(message["data"]))


def _encode(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"cannot send {type(value).__name__} over Redis")
