from __future__ import annotations

from dataclasses import asdict

from meetmind.common.timestamps import utc_iso
from meetmind.modules.chat.models.chat import ChatMessage


def message_view(message: ChatMessage) -> dict:
    return {**asdict(message), "created_at": utc_iso(message.created_at)}
