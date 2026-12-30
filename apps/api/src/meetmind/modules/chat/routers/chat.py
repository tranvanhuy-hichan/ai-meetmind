from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.chat.schemas.chat import MessageBody, message_view

router = APIRouter(prefix="/api/meetings/{meeting_id}/messages", tags=["chat"])


@router.get("")
async def list_messages(meeting_id: str, user: CurrentUser, c: AppContainer) -> list[dict]:
    messages = await c.chat.history(meeting_id, user.id)
    return [message_view(message) for message in messages]


@router.post("")
async def send_message(meeting_id: str, body: MessageBody, user: CurrentUser, c: AppContainer) -> dict:
    message = await c.chat.send(meeting_id, user.id, body.text)
    return message_view(message)
