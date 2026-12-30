from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from meetmind.api.container import Container
from meetmind.api.deps import current_user, get_container
from meetmind.api.security import create_token
from meetmind.modules.guest.guest_model import GuestStatus
from meetmind.modules.auth.auth_model import User

router = APIRouter(prefix="/api", tags=["guests"])

_GUEST_TOKEN_HOURS = 12


class KnockBody(BaseModel):
    name: str = Field(max_length=120)


class SecretBody(BaseModel):
    secret: str = Field(max_length=64)


class DecisionBody(BaseModel):
    approve: bool


# --- without signing in ------------------------------------------------------------------------------------------


@router.get("/guest/{code}")
async def guest_door(code: str, c: Container = Depends(get_container)) -> dict:
    meeting = await c.guests.meeting_behind(code)
    return {"title": meeting.title}


@router.post("/guest/{code}/requests", status_code=201)
async def knock(code: str, body: KnockBody, c: Container = Depends(get_container)) -> dict:
    request_id, secret = await c.guests.knock(code, body.name)
    return {"id": request_id, "secret": secret}


@router.post("/guest/requests/{request_id}/status")
async def guest_status(request_id: str, body: SecretBody, c: Container = Depends(get_container)) -> dict:
    """The secret is in the body so that it does not end up in the logs of the servers on the way."""
    request = await c.guests.answer(request_id, body.secret)
    token = None
    if request.status == GuestStatus.APPROVED and request.user_id:
        token = create_token(request.user_id, c.settings.jwt_secret, _GUEST_TOKEN_HOURS, guest_of=request.meeting_id)
    return {"status": request.status, "token": token, "meeting_id": request.meeting_id if token else None}


# --- the host ----------------------------------------------------------------------------------------------------


@router.get("/meetings/{meeting_id}/guests")
async def guests(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    code, waiting = await c.guests.overview(meeting_id, user.id)
    return {"code": code, "waiting": [{"id": r.id, "name": r.name} for r in waiting]}


@router.post("/meetings/{meeting_id}/guests/link")
async def open_link(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    return {"code": await c.guests.open_link(meeting_id, user.id)}


@router.delete("/meetings/{meeting_id}/guests/link", status_code=204)
async def close_link(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> None:
    await c.guests.close_link(meeting_id, user.id)


@router.post("/meetings/{meeting_id}/guests/requests/{request_id}", status_code=204)
async def decide(
    meeting_id: str, request_id: str, body: DecisionBody, user: User = Depends(current_user), c: Container = Depends(get_container)
) -> None:
    await c.guests.decide(meeting_id, user.id, request_id, body.approve)
