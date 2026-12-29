from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from meetmind.api.container import Container
from meetmind.api.deps import current_user, get_container
from meetmind.domain.models import User

router = APIRouter(prefix="/api/meetings/{meeting_id}/polls", tags=["polls"])


class PollBody(BaseModel):
    question: str
    options: list[str] = Field(max_length=20)
    is_multiple: bool = False


class VoteBody(BaseModel):
    choices: list[int] = Field(max_length=20)


@router.get("")
async def list_polls(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> list[dict]:
    return await c.polls.list_for(meeting_id, user.id)


@router.post("")
async def create_poll(
    meeting_id: str, body: PollBody, user: User = Depends(current_user), c: Container = Depends(get_container)
) -> dict:
    return await c.polls.create(meeting_id, user.id, body.question, body.options, body.is_multiple)


@router.put("/{poll_id}/vote")
async def vote(
    meeting_id: str, poll_id: str, body: VoteBody, user: User = Depends(current_user), c: Container = Depends(get_container)
) -> dict:
    return await c.polls.vote(meeting_id, poll_id, user.id, body.choices)


@router.post("/{poll_id}/close", status_code=204)
async def close_poll(
    meeting_id: str, poll_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)
) -> None:
    await c.polls.close(meeting_id, poll_id, user.id)
