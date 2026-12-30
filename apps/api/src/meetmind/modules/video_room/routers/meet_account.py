from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Query
from fastapi.responses import RedirectResponse

from meetmind.app.container import Container
from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.common.errors import DomainError, Invalid
from meetmind.modules.meeting.models.platform import LABEL, MEET, ZOOM
from meetmind.modules.video_room.services.meet_room import MeetRoomService

router = APIRouter(prefix="/api", tags=["google"])

_CONSENT = {MEET: "Google", ZOOM: "Zoom"}


@router.post("/meetings/{meeting_id}/meet-room")
async def start_meet_room(meeting_id: str, user: CurrentUser, c: AppContainer, host: bool = Query(False)) -> dict:
    meeting = await c.access.get_meeting(meeting_id)
    platform = meeting.platform
    rooms = _rooms(c, platform)
    if rooms is None:
        if platform == ZOOM:
            raise Invalid("Chưa cấu hình tạo cuộc họp Zoom (cần ZOOM_CLIENT_ID và ZOOM_CLIENT_SECRET)")
        raise Invalid("Chưa cấu hình tạo phòng Meet (cần GOOGLE_CLIENT_ID và GOOGLE_CLIENT_SECRET)")

    host_only = host and platform == ZOOM
    authorize_url = await rooms.begin(meeting_id, user.id, host_only=host_only)
    return {"authorize_url": authorize_url}


@router.get("/google/callback")
async def google_callback(
    c: AppContainer, state: str = Query(""), code: str = Query(""), error: str = Query("")
) -> RedirectResponse:
    return await _callback(c, MEET, state, code, error)


@router.get("/zoom/callback")
async def zoom_callback(
    c: AppContainer, state: str = Query(""), code: str = Query(""), error: str = Query(""), error_description: str = Query("")
) -> RedirectResponse:
    return await _callback(c, ZOOM, state, code, error, error_description)


def _rooms(c: Container, platform: str) -> MeetRoomService | None:
    if platform == ZOOM:
        return c.zoom_rooms
    return c.meet_rooms


async def _callback(c: Container, platform: str, state: str, code: str, error: str, detail: str = "") -> RedirectResponse:
    app_url = c.settings.app_url.rstrip("/")
    rooms = _rooms(c, platform)
    if rooms is None:
        message = f"Chưa cấu hình tạo phòng {LABEL[platform]}"
        return _error_redirect(f"{app_url}/", message)

    try:
        if error or not code:
            raise Invalid(_consent_error_message(platform, state, error, detail))
        meeting_id = await rooms.complete(state, code)
    except DomainError as failure:
        meeting_id = _meeting_of(rooms, state)
        target = f"{app_url}/"
        if meeting_id:
            target = f"{app_url}/meetings/{meeting_id}"
        return _error_redirect(target, str(failure))

    return RedirectResponse(f"{app_url}/meetings/{meeting_id}?meet=ok")


def _error_redirect(target: str, message: str) -> RedirectResponse:
    return RedirectResponse(f"{target}?meet=error&msg={quote(message)}")


def _consent_error_message(platform: str, state: str, error: str, detail: str) -> str:
    if error == "access_denied":
        return f"Bạn đã từ chối cấp quyền tạo phòng {LABEL[platform]}"

    message = f"{_CONSENT[platform]} không trả về mã xác nhận"
    if error:
        message += f" ({error}: {detail})"
    if not state:
        message += ". Hãy bắt đầu lại từ nút tạo phòng trong MeetMind"
    return message


def _meeting_of(rooms: MeetRoomService, state: str) -> str | None:
    try:
        return rooms._verify(state)["m"]
    except DomainError:
        return None
