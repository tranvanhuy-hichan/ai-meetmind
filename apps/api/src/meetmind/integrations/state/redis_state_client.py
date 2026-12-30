from __future__ import annotations

import json
import time
from dataclasses import asdict
from typing import Callable

from redis.asyncio import Redis

from meetmind.modules.room.models.room import Connection, PresenterState, RaisedHand
from meetmind.modules.live.models.worker import Worker, WorkerKind

PRESENCE_TTL_S = 60
PRESENTER_TTL_S = 24 * 3600
LEASE_TTL_MS = 30_000
WORKER_TTL_MS = 30_000

# Only the current presenter may move, so the check and the write have to be one step.
_MOVE = """
if redis.call('HGET', KEYS[1], 'user_id') ~= ARGV[1] then return false end
redis.call('HSET', KEYS[1], 'position', ARGV[2])
return redis.call('HINCRBY', KEYS[1], 'seq', 1)
"""

_PUT_IF_ABSENT = """
if redis.call('EXISTS', KEYS[1]) == 1 then return 0 end
redis.call('HSET', KEYS[1], 'user_id', ARGV[1], 'name', ARGV[2], 'seq', 0)
redis.call('EXPIRE', KEYS[1], ARGV[3])
return 1
"""

# A missing lease is taken back: Redis may have restarted while the owner kept working.
_RENEW = """
local owner = redis.call('GET', KEYS[1])
if owner and owner ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[1], 'PX', ARGV[2])
return 1
"""

_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""


class RedisPresenceStore:
    def __init__(self, redis: Redis, ttl_s: int = PRESENCE_TTL_S, clock: Callable[[], float] = time.time):
        self._redis = redis
        self._ttl = ttl_s
        self._clock = clock

    async def save(self, conn: Connection) -> None:
        key = self._key(conn.meeting_id)
        value = asdict(conn)
        value["expires_at"] = self._clock() + self._ttl
        async with self._redis.pipeline(transaction=True) as pipeline:
            pipeline.hset(key, conn.conn_id, json.dumps(value))
            pipeline.expire(key, self._ttl)
            await pipeline.execute()

    async def remove(self, conn: Connection) -> None:
        await self._redis.hdel(self._key(conn.meeting_id), conn.conn_id)

    async def connections(self, meeting_id: str) -> list[Connection]:
        key = self._key(meeting_id)
        now = self._clock()
        alive: list[Connection] = []
        expired: list[str] = []
        fields = await self._redis.hgetall(key)
        for conn_id, raw in fields.items():
            value = json.loads(raw)
            if value.pop("expires_at") < now:
                expired.append(conn_id)
            else:
                alive.append(Connection(**value))
        if expired:
            await self._redis.hdel(key, *expired)
        return alive

    @staticmethod
    def _key(meeting_id: str) -> str:
        return f"meetmind:presence:{meeting_id}"


class RedisPresenterStore:
    def __init__(self, redis: Redis):
        self._redis = redis

    async def get(self, meeting_id: str) -> PresenterState | None:
        fields = await self._redis.hgetall(self._key(meeting_id))
        if not fields:
            return None
        position = None
        if fields.get("position"):
            position = json.loads(fields["position"])
        return PresenterState(fields["user_id"], fields["name"], position, int(fields["seq"]))

    async def put(self, meeting_id: str, state: PresenterState) -> None:
        key = self._key(meeting_id)
        async with self._redis.pipeline(transaction=True) as pipeline:
            pipeline.delete(key)
            pipeline.hset(key, mapping={"user_id": state.user_id, "name": state.name, "seq": state.seq})
            pipeline.expire(key, PRESENTER_TTL_S)
            await pipeline.execute()

    async def put_if_absent(self, meeting_id: str, state: PresenterState) -> bool:
        key = self._key(meeting_id)
        stored = await self._redis.eval(_PUT_IF_ABSENT, 1, key, state.user_id, state.name, PRESENTER_TTL_S)
        return bool(stored)

    async def move(self, meeting_id: str, user_id: str, position: dict) -> int | None:
        key = self._key(meeting_id)
        seq = await self._redis.eval(_MOVE, 1, key, user_id, json.dumps(position))
        if not seq:
            return None
        return int(seq)

    async def delete(self, meeting_id: str) -> bool:
        deleted_count = await self._redis.delete(self._key(meeting_id))
        return deleted_count > 0

    @staticmethod
    def _key(meeting_id: str) -> str:
        return f"meetmind:presenter:{meeting_id}"


class RedisHandStore:
    def __init__(self, redis: Redis, clock: Callable[[], float] = time.time):
        self._redis = redis
        self._clock = clock

    async def add(self, meeting_id: str, user_id: str, name: str) -> None:
        key = self._key(meeting_id)
        async with self._redis.pipeline(transaction=True) as pipeline:
            value = {"name": name, "raised_at": self._clock()}
            pipeline.hsetnx(key, user_id, json.dumps(value))
            pipeline.expire(key, PRESENTER_TTL_S)
            await pipeline.execute()

    async def remove(self, meeting_id: str, user_id: str) -> None:
        await self._redis.hdel(self._key(meeting_id), user_id)

    async def clear(self, meeting_id: str) -> None:
        await self._redis.delete(self._key(meeting_id))

    async def list(self, meeting_id: str) -> list[RaisedHand]:
        fields = await self._redis.hgetall(self._key(meeting_id))

        hands = []
        for user_id, raw in fields.items():
            value = json.loads(raw)
            hands.append(RaisedHand(user_id, **value))
        return sorted(hands, key=_raised_at)

    @staticmethod
    def _key(meeting_id: str) -> str:
        return f"meetmind:hands:{meeting_id}"


class RedisMeetingLeases:
    def __init__(self, redis: Redis, node_id: str, ttl_ms: int = LEASE_TTL_MS):
        self._redis = redis
        self._node_id = node_id
        self._ttl = ttl_ms

    async def acquire(self, meeting_id: str) -> bool:
        acquired = await self._redis.set(self._key(meeting_id), self._node_id, nx=True, px=self._ttl)
        return bool(acquired)

    async def renew(self, meeting_id: str) -> bool:
        renewed = await self._redis.eval(_RENEW, 1, self._key(meeting_id), self._node_id, self._ttl)
        return bool(renewed)

    async def release(self, meeting_id: str) -> None:
        await self._redis.eval(_RELEASE, 1, self._key(meeting_id), self._node_id)

    async def is_held(self, meeting_id: str) -> bool:
        existing_count = await self._redis.exists(self._key(meeting_id))
        return existing_count > 0

    @staticmethod
    def _key(meeting_id: str) -> str:
        return f"meetmind:lease:{meeting_id}"


class RedisWorkerRegistry:
    def __init__(self, redis: Redis, ttl_ms: int = WORKER_TTL_MS):
        self._redis = redis
        self._ttl = ttl_ms

    async def announce(self, kind: WorkerKind, worker: Worker) -> None:
        await self._redis.set(self._key(kind, worker.address), worker.name, px=self._ttl)

    async def withdraw(self, kind: WorkerKind, worker: Worker) -> None:
        await self._redis.delete(self._key(kind, worker.address))

    async def alive(self, kind: WorkerKind) -> list[Worker]:
        prefix = self._key(kind, "")
        workers = []
        async for key in self._redis.scan_iter(match=f"{prefix}*"):
            name = await self._redis.get(key)
            if name is not None:    # it may have expired since the scan
                address = key.removeprefix(prefix)
                workers.append(Worker(name, address))
        return sorted(workers, key=_address)

    @staticmethod
    def _key(kind: WorkerKind, address: str) -> str:
        return f"meetmind:worker:{kind.value}:{address}"


def _raised_at(hand: RaisedHand) -> float:
    return hand.raised_at


def _address(worker: Worker) -> str:
    return worker.address
