from __future__ import annotations

from meetmind.modules.meeting.access_service import AccessService
from meetmind.common.errors import Invalid
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.chat.chat_mapper import message_view
from meetmind.modules.chat.chat_model import ChatMessage
from meetmind.modules.chat.chat_ports import ChatRepository

MAX_LENGTH = 2000
HISTORY = 200


class ChatService:
    """Text messages between the people of one meeting."""

    def __init__(self, store: ChatRepository, access: AccessService, bus: EventBus):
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
