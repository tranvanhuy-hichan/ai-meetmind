from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.common.errors import Invalid

router = APIRouter(prefix="/api/meetings", tags=["video"])


@router.post("/{meeting_id}/video-token")
async def create_video_token(meeting_id: str, user: CurrentUser, c: AppContainer) -> dict:
    """What the browser needs to enter the LiveKit room of this meeting."""
    if c.video_rooms is None:
        raise Invalid("Chưa cấu hình LiveKit (cần LIVEKIT_URL, LIVEKIT_API_KEY và LIVEKIT_API_SECRET)")
    video_pass = await c.video_rooms.enter(meeting_id, user)
    c.spawn(c.meetings.start_on_entry(meeting_id))  # the person need not wait for the transcript to connect
    return {"url": video_pass.url, "token": video_pass.token}
