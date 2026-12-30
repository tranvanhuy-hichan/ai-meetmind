from __future__ import annotations

from typing import Protocol

from meetmind.modules.chat.chat_model import ChatMessage


class ChatRepository(Protocol):
    async def add(self, meeting_id: str, user_id: str, name: str, text: str) -> ChatMessage: ...

    async def latest(self, meeting_id: str, limit: int) -> list[ChatMessage]:
        """The newest messages, oldest first."""
        ...
