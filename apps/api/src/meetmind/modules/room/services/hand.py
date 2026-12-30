from __future__ import annotations

from meetmind.common.errors import PermissionDenied
from meetmind.common.ports import EventBus
from meetmind.modules.room.ports.room import HandStore
from meetmind.modules.meeting.services.access import Actor
from meetmind.modules.room.services.presence import PresenceRegistry
from meetmind.common.topics import meeting_topic


class HandService:
    def __init__(self, bus: EventBus, store: HandStore, presence: PresenceRegistry):
        self._bus = bus
        self._store = store
        self._presence = presence

    async def queue(self, meeting_id: str) -> list[dict]:
        people = await self._presence.online(meeting_id)
        online_ids = {person["user_id"] for person in people}
        hands = await self._store.list(meeting_id)

        queue = []
        for hand in hands:
            if hand.user_id in online_ids:
                queue.append({"user_id": hand.user_id, "name": hand.name})
        return queue

    async def raise_hand(self, meeting_id: str, actor: Actor) -> None:
        await self._store.add(meeting_id, actor.user_id, actor.name)
        await self.announce(meeting_id)

    async def lower(self, meeting_id: str, actor: Actor, user_id: str) -> None:
        if user_id != actor.user_id and not actor.can_manage:
            raise PermissionDenied("Chỉ chủ trì mới hạ tay của người khác")
        await self._store.remove(meeting_id, user_id)
        await self.announce(meeting_id)

    async def lower_all(self, meeting_id: str, actor: Actor) -> None:
        if not actor.can_manage:
            raise PermissionDenied("Chỉ chủ trì mới hạ tay của mọi người")
        await self._store.clear(meeting_id)
        await self.announce(meeting_id)

    async def announce(self, meeting_id: str) -> None:
        hands = await self.queue(meeting_id)
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, {"type": "hands", "hands": hands})
