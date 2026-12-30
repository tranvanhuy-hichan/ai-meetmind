from __future__ import annotations

from dataclasses import dataclass

from meetmind.modules.video_room.video_room_ports import VideoRooms
from meetmind.modules.meeting.access_service import AccessService
from meetmind.common.errors import Invalid
from meetmind.modules.auth.auth_model import User
from meetmind.modules.meeting.platform_model import LIVEKIT, livekit_room


@dataclass
class VideoPass:
    """What a browser needs to enter the video room of a meeting."""

    url: str
    token: str


class VideoRoomService:
    """Lets the participants of a meeting, and nobody else, into its LiveKit room."""

    def __init__(self, access: AccessService, rooms: VideoRooms):
        self._access = access
        self._rooms = rooms

    async def enter(self, meeting_id: str, user: User) -> VideoPass:
        await self._access.member(meeting_id, user.id)
        meeting = await self._access.open_meeting(meeting_id)
        if meeting.platform != LIVEKIT:
            raise Invalid("Phiên họp này không dùng phòng LiveKit")
        token = self._rooms.issue_token(livekit_room(meeting_id), user.id, user.name, audio_only=meeting.audio_only)
        return VideoPass(self._rooms.url, token)
