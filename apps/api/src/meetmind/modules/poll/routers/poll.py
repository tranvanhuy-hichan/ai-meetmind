from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.poll.schemas.poll import PollBody, VoteBody

router = APIRouter(prefix="/api/meetings/{meeting_id}/polls", tags=["polls"])


@router.get("")
async def list_polls(meeting_id: str, user: CurrentUser, app: AppContainer) -> list[dict]:
    return await app.polls.list_for(meeting_id, user.id)


@router.post("")
async def create_poll(meeting_id: str, body: PollBody, user: CurrentUser, app: AppContainer) -> dict:
    return await app.polls.create(meeting_id, user.id, body.question, body.options, body.is_multiple)


@router.put("/{poll_id}/vote")
async def vote(meeting_id: str, poll_id: str, body: VoteBody, user: CurrentUser, app: AppContainer) -> dict:
    return await app.polls.vote(meeting_id, poll_id, user.id, body.choices)


@router.post("/{poll_id}/close", status_code=204)
async def close_poll(meeting_id: str, poll_id: str, user: CurrentUser, app: AppContainer) -> None:
    await app.polls.close(meeting_id, poll_id, user.id)
