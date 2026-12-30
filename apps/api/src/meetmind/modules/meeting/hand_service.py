from __future__ import annotations

from meetmind.common.errors import PermissionDenied
from meetmind.common.ports import EventBus
from meetmind.modules.meeting.meeting_ports import HandStore
from meetmind.modules.meeting.access_service import Actor
from meetmind.modules.meeting.presence_service import PresenceRegistry
from meetmind.common.topics import meeting_topic


class HandService:
    """Raised hands of a meeting, in the order they went up: the queue of people who want to speak.

    Somebody whose connection drops (a phone that locks) is left out of the queue while away, and has the same
    place again on return.
    """

    def __init__(self, bus: EventBus, store: HandStore, presence: PresenceRegistry):
        self._bus = bus
        self._store = store
        self._presence = presence

    async def queue(self, meeting_id: str) -> list[dict]:
        online = {person["user_id"] for person in await self._presence.online(meeting_id)}
        hands = await self._store.list(meeting_id)
        return [{"user_id": hand.user_id, "name": hand.name} for hand in hands if hand.user_id in online]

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
        """The whole queue every time, so a client can never drift from it."""
        await self._bus.publish(meeting_topic(meeting_id), {"type": "hands", "hands": await self.queue(meeting_id)})
