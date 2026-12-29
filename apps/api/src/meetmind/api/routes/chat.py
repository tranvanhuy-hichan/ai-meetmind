from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from meetmind.api.container import Container
from meetmind.api.deps import current_user, get_container
from meetmind.application.services.chat import message_view
from meetmind.domain.models import User

router = APIRouter(prefix="/api/meetings/{meeting_id}/messages", tags=["chat"])


class MessageBody(BaseModel):
    text: str


@router.get("")
async def list_messages(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> list[dict]:
    return [message_view(message) for message in await c.chat.history(meeting_id, user.id)]


@router.post("")
async def send_message(
    meeting_id: str, body: MessageBody, user: User = Depends(current_user), c: Container = Depends(get_container)
) -> dict:
    return message_view(await c.chat.send(meeting_id, user.id, body.text))
