from __future__ import annotations

from fastapi import APIRouter, Depends

from meetmind.app.container import Container
from meetmind.app.deps import current_user, get_container
from meetmind.modules.auth.auth_model import User
from meetmind.modules.chat.chat_mapper import message_view
from meetmind.modules.chat.chat_schema import MessageBody

router = APIRouter(prefix="/api/meetings/{meeting_id}/messages", tags=["chat"])


@router.get("")
async def list_messages(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> list[dict]:
    return [message_view(message) for message in await c.chat.history(meeting_id, user.id)]


@router.post("")
async def send_message(
    meeting_id: str, body: MessageBody, user: User = Depends(current_user), c: Container = Depends(get_container)
) -> dict:
    return message_view(await c.chat.send(meeting_id, user.id, body.text))
