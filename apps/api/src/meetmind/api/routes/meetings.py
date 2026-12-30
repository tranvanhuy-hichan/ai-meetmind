from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from meetmind.api.container import Container
from meetmind.api.deps import current_user, get_container
from meetmind.integrations.meet.zoom_client import sdk_signature
from meetmind.common.errors import Invalid
from meetmind.common.languages import LANGUAGES
from meetmind.modules.guest.guest_model import is_guest
from meetmind.domain.models import ListedMeeting, Meeting, MeetingFilter, MeetingStatus, Participant
from meetmind.modules.auth.auth_model import User
from meetmind.domain.platforms import zoom_meeting_number
from meetmind.modules.document.document_mapper import document_view

_ZAK_TTL_S = 105 * 60  # a Zoom host token lasts about two hours; stop using it a little earlier

router = APIRouter(prefix="/api/meetings", tags=["meetings"])


class CreateBody(BaseModel):
    org_id: str
    title: str
    meet_url: str | None = None
    platform: str | None = None
    scheduled_at: datetime | None = None
    invite_only: bool = True
    audio_only: bool = False
    push_to_talk: bool = False
    same_room: bool = False


class JoinBody(BaseModel):
    invite_code: str


class UpdateBody(BaseModel):
    """Only the fields that are sent are changed."""

    meet_url: str | None = None
    invite_only: bool | None = None
    scheduled_at: datetime | None = None


class LangBody(BaseModel):
    display_lang: str | None = None


class RoleBody(BaseModel):
    role: str


class InviteBody(BaseModel):
    emails: list[str] = Field(max_length=200)


def meeting_view(meeting: Meeting, role: str | None, is_live: bool | None = None) -> dict:
    """`role` is None for someone who may join but has not: they do not get the link to the call."""
    can_manage = role in ("host", "cohost")
    return {
        "id": meeting.id,
        "org_id": meeting.org_id,
        "title": meeting.title,
        "status": meeting.status,
        "is_live": MeetingStatus(meeting.status).is_live if is_live is None else is_live,
        "meet_url": meeting.meet_url if role else None,
        "platform": meeting.platform,
        "invite_only": meeting.invite_only,
        "audio_only": meeting.audio_only,
        "push_to_talk": meeting.push_to_talk,
        "same_room": meeting.same_room,
        "invite_code": meeting.invite_code if can_manage else None,
        "scheduled_at": meeting.scheduled_at,
        "started_at": meeting.started_at,
        "ended_at": meeting.ended_at,
        "created_at": meeting.created_at,
        "role": role,
    }


def listed_view(listed: ListedMeeting) -> dict:
    match = listed.match
    return {
        **meeting_view(listed.meeting, listed.role, listed.is_live),
        "match": match and {"kind": match.kind, "text": match.text, "speaker": match.speaker},
    }


def participant_view(p: Participant, hide_email: bool = False) -> dict:
    email = "" if hide_email or is_guest(p.email) else p.email
    return {"user_id": p.user_id, "name": p.name, "email": email, "is_guest": is_guest(p.email), "role": p.role, "display_lang": p.display_lang}


@router.get("")
async def list_meetings(
    state: MeetingFilter = MeetingFilter.ALL,
    org_id: str | None = None,
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    user: User = Depends(current_user),
    c: Container = Depends(get_container),
) -> dict:
    found = await c.directory.page(user.id, state, org_id, q, page, page_size)
    items = [listed_view(listed) for listed in found.items]
    return {"items": items, "page": page, "page_size": page_size, "total": found.counts[state.value], "counts": found.counts}


@router.get("/overview")
async def overview(user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    lists = await c.directory.overview(user.id)
    return {name: [listed_view(listed) for listed in items] for name, items in lists.items()}


@router.post("")
async def create_meeting(body: CreateBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    meeting = await c.meetings.create(
        user.id, body.org_id, body.title, body.meet_url, body.scheduled_at, body.platform, body.invite_only,
        audio_only=body.audio_only, push_to_talk=body.push_to_talk, same_room=body.same_room,
    )
    return meeting_view(meeting, "host")


@router.post("/join")
async def join_meeting(body: JoinBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    meeting = await c.meetings.join_by_code(user.id, body.invite_code)
    actor = await c.access.member(meeting.id, user.id)
    return meeting_view(meeting, actor.role.value)


@router.post("/{meeting_id}/join")
async def join_from_org(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    meeting = await c.meetings.join_from_org(user.id, meeting_id)
    actor = await c.access.member(meeting_id, user.id)
    return meeting_view(meeting, actor.role.value)


@router.get("/{meeting_id}")
async def get_meeting(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    actor = await c.access.member(meeting_id, user.id)
    meeting = await c.access.meeting(meeting_id)
    participants = await c.meetings.participants(meeting_id)
    mine = next((p for p in participants if p.user_id == user.id), None)
    return {
        "meeting": meeting_view(meeting, actor.role.value, await c.directory.is_live(meeting)),
        "me": {"user_id": user.id, "name": user.name, "role": actor.role.value, "display_lang": mine.display_lang if mine else None},
        "participants": [participant_view(p, hide_email=is_guest(user.email)) for p in participants],
        "documents": [document_view(d) for d in await c.repo.list_documents(meeting_id)],
        "presenter": await c.presenter.state(meeting_id),
        "online": await c.presence.online(meeting_id),
        "has_minutes": await c.minutes.get(meeting_id) is not None,
    }


@router.patch("/{meeting_id}")
async def update_meeting(meeting_id: str, body: UpdateBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    if "meet_url" in body.model_fields_set:
        await c.meetings.set_meet_url(meeting_id, user.id, body.meet_url)
    if body.invite_only is not None:
        await c.meetings.set_invite_only(meeting_id, user.id, body.invite_only)
    if "scheduled_at" in body.model_fields_set:
        await c.meetings.set_schedule(meeting_id, user.id, body.scheduled_at)
    actor = await c.access.member(meeting_id, user.id)
    return meeting_view(await c.access.meeting(meeting_id), actor.role.value)


@router.get("/{meeting_id}/zoom-sdk")
async def zoom_sdk(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    """What the browser needs to put a Zoom meeting inside the room page."""
    await c.access.member(meeting_id, user.id)
    meeting = await c.access.meeting(meeting_id)
    number = zoom_meeting_number(meeting.meet_url) if meeting.platform == "zoom" else None
    if number is None:
        raise Invalid("Phiên họp này chưa có link Zoom hợp lệ để nhúng")
    if not (c.settings.zoom_client_id and c.settings.zoom_client_secret):
        raise Invalid("Chưa cấu hình Zoom (cần ZOOM_CLIENT_ID và ZOOM_CLIENT_SECRET)")
    # Only the user whose Zoom account created the room can join it as host, and only while their token is fresh.
    fresh = (
        meeting.zoom_zak_at is not None
        and (datetime.now(timezone.utc) - meeting.zoom_zak_at.astimezone(timezone.utc)).total_seconds() < _ZAK_TTL_S
    )
    is_host = bool(meeting.zoom_zak) and meeting.zoom_host_id == user.id and fresh
    return {
        "sdk_key": c.settings.zoom_client_id,
        "signature": sdk_signature(
            c.settings.zoom_client_id, c.settings.zoom_client_secret, number, role=1 if is_host else 0
        ),
        "meeting_number": number,
        "password": meeting.zoom_password or "",
        "user_name": user.name,
        "zak": meeting.zoom_zak if is_host else "",
        "host": is_host,
        # the owner of the room can still become its host by signing in to Zoom again
        "can_host_again": not is_host and meeting.owner_id == user.id,
    }


@router.post("/{meeting_id}/start", status_code=202)
async def start_meeting(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    await c.meetings.start(meeting_id, user.id)
    return {"ok": True}


@router.post("/{meeting_id}/end", status_code=202)
async def end_meeting(meeting_id: str, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    await c.meetings.end(meeting_id, user.id)
    return {"ok": True}


@router.put("/{meeting_id}/me")
async def set_my_language(meeting_id: str, body: LangBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    await c.meetings.set_display_lang(meeting_id, user.id, body.display_lang)
    return {"ok": True}


@router.post("/{meeting_id}/invitations")
async def invite_by_email(meeting_id: str, body: InviteBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    result = await c.meetings.invite_by_email(meeting_id, user.id, body.emails)
    return {"added": result.added, "invited": result.invited, "skipped": result.skipped, "email_failed": result.email_failed}


@router.put("/{meeting_id}/participants/{user_id}")
async def set_role(meeting_id: str, user_id: str, body: RoleBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    await c.meetings.set_role(meeting_id, user.id, user_id, body.role)
    return {"ok": True}


languages_router = APIRouter(prefix="/api", tags=["meta"])


@languages_router.get("/languages")
async def languages() -> list[dict]:
    labels = {
        "vi": "Tiếng Việt", "en": "English", "ja": "日本語", "ko": "한국어", "zh": "中文",
        "fr": "Français", "de": "Deutsch", "es": "Español", "th": "ไทย",
    }
    return [{"code": code, "label": labels.get(code, name)} for code, name in LANGUAGES.items()]


@languages_router.get("/config")
async def public_config(c: Container = Depends(get_container)) -> dict:
    return {
        "demo": c.config["bot"].get("adapter") == "fake",
        "google_client_id": c.settings.google_client_id or None,
        "email_code": c.auth.email_code_enabled,
        "meet_rooms": c.meet_rooms is not None,
        "zoom_rooms": c.zoom_rooms is not None,
        "livekit": c.video_rooms is not None,
    }
