from __future__ import annotations

from dataclasses import dataclass

from meetmind.modules.video_room.ports.video_room import VideoRooms
from meetmind.modules.meeting.services.access import AccessService
from meetmind.common.errors import Invalid
from meetmind.modules.auth.models.auth import User
from meetmind.modules.meeting.models.platform import LIVEKIT, livekit_room


@dataclass
class VideoPass:
    url: str
    token: str


class VideoRoomService:
    def __init__(self, access: AccessService, rooms: VideoRooms):
        self._access = access
        self._rooms = rooms

    async def enter(self, meeting_id: str, user: User) -> VideoPass:
        await self._access.require_member(meeting_id, user.id)
        meeting = await self._access.get_open_meeting(meeting_id)
        if meeting.platform != LIVEKIT:
            raise Invalid("Phiên họp này không dùng phòng LiveKit")
        room = livekit_room(meeting_id)
        token = self._rooms.issue_token(room, user.id, user.name, audio_only=meeting.audio_only)
        return VideoPass(self._rooms.url, token)
