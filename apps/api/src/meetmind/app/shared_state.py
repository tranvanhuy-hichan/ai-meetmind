from __future__ import annotations

from dataclasses import dataclass

from redis.asyncio import Redis

from meetmind.app.settings import Settings
from meetmind.common.ports import EventBus
from meetmind.modules.room.ports.room import HandStore, PresenceStore, PresenterStore
from meetmind.modules.meeting.ports.meeting import MeetingLeases
from meetmind.modules.live.ports.live import WorkerRegistry
from meetmind.integrations.bus.memory_bus_client import MemoryBus
from meetmind.integrations.bus.redis_bus_client import RedisBus
from meetmind.integrations.state.memory_state_client import (
    MemoryMeetingLeases,
    MemoryPresenceStore,
    MemoryHandStore,
    MemoryPresenterStore,
    MemoryWorkerRegistry,
)
from meetmind.integrations.state.redis_state_client import (
    RedisMeetingLeases,
    RedisPresenceStore,
    RedisHandStore,
    RedisPresenterStore,
    RedisWorkerRegistry,
)


@dataclass
class SharedState:
    bus: EventBus
    presence: PresenceStore
    presenters: PresenterStore
    hands: HandStore
    leases: MeetingLeases
    workers: WorkerRegistry
    redis: Redis | None = None

    async def open(self) -> None:
        if isinstance(self.bus, RedisBus):
            await self.bus.start()

    async def close(self) -> None:
        if isinstance(self.bus, RedisBus):
            await self.bus.close()
        if self.redis is not None:
            await self.redis.aclose()

    async def is_healthy(self) -> bool:
        if self.redis is None:
            return True
        try:
            reply = await self.redis.ping()
            return bool(reply)
        except Exception:
            return False


def build_shared_state(settings: Settings) -> SharedState:
    if not settings.redis_url:
        return SharedState(
            bus=MemoryBus(),
            presence=MemoryPresenceStore(),
            presenters=MemoryPresenterStore(),
            hands=MemoryHandStore(),
            leases=MemoryMeetingLeases(),
            workers=MemoryWorkerRegistry(),
        )
    redis = Redis.from_url(settings.redis_url, decode_responses=True, health_check_interval=30)
    return SharedState(
        bus=RedisBus(redis),
        presence=RedisPresenceStore(redis),
        presenters=RedisPresenterStore(redis),
        hands=RedisHandStore(redis),
        leases=RedisMeetingLeases(redis, settings.node_id),
        workers=RedisWorkerRegistry(redis),
        redis=redis,
    )
