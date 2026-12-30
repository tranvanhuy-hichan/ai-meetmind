from __future__ import annotations

from dataclasses import asdict

from meetmind.application.ports import ChatStore
from meetmind.common.ports import EventBus
from meetmind.application.services.access import AccessService
from meetmind.common.timestamps import utc_iso
from meetmind.common.topics import meeting_topic
from meetmind.common.errors import Invalid
from meetmind.domain.models import ChatMessage

MAX_LENGTH = 2000
HISTORY = 200


class ChatService:
    """Text messages between the people of one meeting."""

    def __init__(self, store: ChatStore, access: AccessService, bus: EventBus):
        self._store = store
        self._access = access
        self._bus = bus

    async def history(self, meeting_id: str, user_id: str) -> list[ChatMessage]:
        await self._access.member(meeting_id, user_id)
        return await self._store.latest(meeting_id, HISTORY)

    async def send(self, meeting_id: str, user_id: str, text: str) -> ChatMessage:
        actor = await self._access.member(meeting_id, user_id)
        await self._access.open_meeting(meeting_id)
        text = text.strip()
        if not text:
            raise Invalid("Tin nhắn đang trống")
        if len(text) > MAX_LENGTH:
            raise Invalid(f"Tin nhắn dài tối đa {MAX_LENGTH} ký tự")
        message = await self._store.add(meeting_id, user_id, actor.name, text)
        await self._bus.publish(meeting_topic(meeting_id), {"type": "chat.message", "message": message_view(message)})
        return message


def message_view(message: ChatMessage) -> dict:
    return {**asdict(message), "created_at": utc_iso(message.created_at)}
