from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.chat.mappers.chat import message_view
from meetmind.modules.chat.schemas.chat import MessageBody

router = APIRouter(prefix="/api/meetings/{meeting_id}/messages", tags=["chat"])


@router.get("")
async def list_messages(meeting_id: str, user: CurrentUser, c: AppContainer) -> list[dict]:
    return [message_view(message) for message in await c.chat.history(meeting_id, user.id)]


@router.post("")
async def send_message(meeting_id: str, body: MessageBody, user: CurrentUser, c: AppContainer) -> dict:
    return message_view(await c.chat.send(meeting_id, user.id, body.text))
