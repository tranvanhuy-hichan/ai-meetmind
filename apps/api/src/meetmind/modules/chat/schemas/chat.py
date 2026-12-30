from __future__ import annotations

from pydantic import BaseModel

from meetmind.common.timestamps import utc_iso
from meetmind.modules.chat.models.chat import ChatMessage


class MessageBody(BaseModel):
    text: str


def message_view(message: ChatMessage) -> dict:
    return {
        "id": message.id,
        "meeting_id": message.meeting_id,
        "user_id": message.user_id,
        "name": message.name,
        "text": message.text,
        "created_at": utc_iso(message.created_at),
    }
