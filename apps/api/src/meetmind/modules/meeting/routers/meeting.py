from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Query

from meetmind.app.container import Container
from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.common.errors import Invalid
from meetmind.common.languages import LANGUAGES
from meetmind.integrations.meet.zoom_client import sdk_signature
from meetmind.modules.auth.models.auth import User
from meetmind.modules.document.schemas.document import document_view
from meetmind.modules.guest.models.guest import is_guest
from meetmind.modules.meeting.models.meeting import Meeting, MeetingFilter, Participant
from meetmind.modules.meeting.models.platform import zoom_meeting_number
from meetmind.modules.meeting.schemas.meeting import (
    CreateBody,
    InviteBody,
    JoinBody,
    LangBody,
    RoleBody,
    UpdateBody,
    listed_view,
    meeting_view,
    participant_view,
)

_ZAK_TTL_S = 105 * 60    # a Zoom host token lasts about two hours; stop using it a little earlier
_LANGUAGE_LABELS = {
    "vi": "Tiếng Việt", "en": "English", "ja": "日本語", "ko": "한국어", "zh": "中文",
    "fr": "Français", "de": "Deutsch", "es": "Español", "th": "ไทย",
}

router = APIRouter(prefix="/api/meetings", tags=["meetings"])


@router.get("")
async def list_meetings(
    user: CurrentUser,
    c: AppContainer,
    state: MeetingFilter = MeetingFilter.ALL,
    org_id: str | None = None,
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
) -> dict:
    found = await c.directory.page(user.id, state, org_id, q, page, page_size)
    items = [listed_view(listed) for listed in found.items]
    total = found.counts[state.value]
    return {"items": items, "page": page, "page_size": page_size, "total": total, "counts": found.counts}


@router.get("/overview")
async def overview(user: CurrentUser, c: AppContainer) -> dict:
    lists = await c.directory.overview(user.id)

    views_by_name = {}
    for name, items in lists.items():
        views_by_name[name] = [listed_view(listed) for listed in items]
    return views_by_name


@router.post("")
async def create_meeting(body: CreateBody, user: CurrentUser, c: AppContainer) -> dict:
    meeting = await c.meetings.create(
        user.id,
        body.org_id,
        body.title,
        body.meet_url,
        body.scheduled_at,
        body.platform,
        body.invite_only,
        audio_only=body.audio_only,
        push_to_talk=body.push_to_talk,
        same_room=body.same_room,
    )
    return meeting_view(meeting, "host")


@router.post("/join")
async def join_meeting(body: JoinBody, user: CurrentUser, c: AppContainer) -> dict:
    meeting = await c.meetings.join_by_code(user.id, body.invite_code)
    actor = await c.access.require_member(meeting.id, user.id)
    return meeting_view(meeting, actor.role.value)


@router.post("/{meeting_id}/join")
async def join_from_org(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    meeting = await c.meetings.join_from_org(user.id, meeting_id)
    actor = await c.access.require_member(meeting_id, user.id)
    return meeting_view(meeting, actor.role.value)


@router.get("/{meeting_id}")
async def get_meeting(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    actor = await c.access.require_member(meeting_id, user.id)
    meeting = await c.access.get_meeting(meeting_id)
    participants = await c.meetings.participants(meeting_id)
    my_language = _display_lang_of(participants, user.id)

    is_live = await c.directory.is_live(meeting)
    meeting_data = meeting_view(meeting, actor.role.value, is_live)
    my_data = {"user_id": user.id, "name": user.name, "role": actor.role.value, "display_lang": my_language}

    # guests must not see the email addresses of the others
    hide_email = is_guest(user.email)
    participant_views = [participant_view(participant, hide_email=hide_email) for participant in participants]

    documents = await c.document_repository.list_documents(meeting_id)
    document_views = [document_view(document) for document in documents]

    presenter = await c.presenter.state(meeting_id)
    online = await c.presence.online(meeting_id)
    minutes = await c.minutes.get(meeting_id)

    return {
        "meeting": meeting_data,
        "me": my_data,
        "participants": participant_views,
        "documents": document_views,
        "presenter": presenter,
        "online": online,
        "has_minutes": minutes is not None,
    }


@router.patch("/{meeting_id}")
async def update_meeting(meeting_id: str, body: UpdateBody, user: CurrentUser, c: AppContainer) -> dict:
    # a field that was sent as null clears the value; a field that was not sent is left alone
    if "meet_url" in body.model_fields_set:
        await c.meetings.set_meet_url(meeting_id, user.id, body.meet_url)
    if body.invite_only is not None:
        await c.meetings.set_invite_only(meeting_id, user.id, body.invite_only)
    if "scheduled_at" in body.model_fields_set:
        await c.meetings.set_schedule(meeting_id, user.id, body.scheduled_at)

    actor = await c.access.require_member(meeting_id, user.id)
    meeting = await c.access.get_meeting(meeting_id)
    return meeting_view(meeting, actor.role.value)


@router.get("/{meeting_id}/zoom-sdk")
async def zoom_sdk(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    await c.access.require_member(meeting_id, user.id)
    meeting = await c.access.get_meeting(meeting_id)
    meeting_number = _zoom_number_of(meeting)
    _require_zoom_config(c)
    is_host = _can_join_as_host(meeting, user)

    client_id = c.settings.zoom_client_id
    sdk_role = 0
    zak = ""
    if is_host:
        sdk_role = 1
        zak = meeting.zoom_zak
    signature = sdk_signature(client_id, c.settings.zoom_client_secret, meeting_number, role=sdk_role)

    return {
        "sdk_key": client_id,
        "signature": signature,
        "meeting_number": meeting_number,
        "password": meeting.zoom_password or "",
        "user_name": user.name,
        "zak": zak,
        "host": is_host,
        # the owner of the room can still become its host by signing in to Zoom again
        "can_host_again": not is_host and meeting.owner_id == user.id,
    }


@router.post("/{meeting_id}/start", status_code=202)
async def start_meeting(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    await c.meetings.start(meeting_id, user.id)
    return {"ok": True}


@router.post("/{meeting_id}/end", status_code=202)
async def end_meeting(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    await c.meetings.end(meeting_id, user.id)
    return {"ok": True}


@router.put("/{meeting_id}/me")
async def set_my_language(meeting_id: str, body: LangBody, user: CurrentUser, c: AppContainer) -> dict:
    await c.meetings.set_display_lang(meeting_id, user.id, body.display_lang)
    return {"ok": True}


@router.post("/{meeting_id}/invitations")
async def invite_by_email(meeting_id: str, body: InviteBody, user: CurrentUser, c: AppContainer) -> dict:
    result = await c.meetings.invite_by_email(meeting_id, user.id, body.emails)
    return {
        "added": result.added,
        "invited": result.invited,
        "skipped": result.skipped,
        "email_failed": result.email_failed,
    }


@router.put("/{meeting_id}/participants/{user_id}")
async def set_role(meeting_id: str, user_id: str, body: RoleBody, user: CurrentUser, c: AppContainer) -> dict:
    await c.meetings.set_role(meeting_id, user.id, user_id, body.role)
    return {"ok": True}


languages_router = APIRouter(prefix="/api", tags=["meta"])


@languages_router.get("/languages")
async def languages() -> list[dict]:
    options = []
    for code, name in LANGUAGES.items():
        label = _LANGUAGE_LABELS.get(code, name)
        options.append({"code": code, "label": label})
    return options


@languages_router.get("/config")
async def public_config(c: AppContainer) -> dict:
    return {
        "demo": c.config["bot"].get("adapter") == "fake",
        "google_client_id": c.settings.google_client_id or None,
        "email_code": c.auth.email_code_enabled,
        "meet_rooms": c.meet_rooms is not None,
        "zoom_rooms": c.zoom_rooms is not None,
        "livekit": c.video_rooms is not None,
    }


def _display_lang_of(participants: list[Participant], user_id: str) -> str | None:
    for participant in participants:
        if participant.user_id == user_id:
            return participant.display_lang
    return None


def _zoom_number_of(meeting: Meeting) -> str:
    number = None
    if meeting.platform == "zoom":
        number = zoom_meeting_number(meeting.meet_url)
    if number is None:
        raise Invalid("Phiên họp này chưa có link Zoom hợp lệ để nhúng")
    return number


def _require_zoom_config(c: Container) -> None:
    if not c.settings.zoom_client_id or not c.settings.zoom_client_secret:
        raise Invalid("Chưa cấu hình Zoom (cần ZOOM_CLIENT_ID và ZOOM_CLIENT_SECRET)")


# Only the user whose Zoom account created the room can join it as host, and only while their token is fresh.
def _can_join_as_host(meeting: Meeting, user: User) -> bool:
    if not meeting.zoom_zak or meeting.zoom_host_id != user.id:
        return False
    if meeting.zoom_zak_at is None:
        return False
    token_age = datetime.now(timezone.utc) - meeting.zoom_zak_at.astimezone(timezone.utc)
    return token_age.total_seconds() < _ZAK_TTL_S
