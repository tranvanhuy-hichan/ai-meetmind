from __future__ import annotations

from dataclasses import dataclass

from meetmind.common.checks import require_found
from meetmind.common.errors import Invalid, PermissionDenied
from meetmind.modules.meeting.models.meeting import Meeting, MeetingStatus, Participant, Role
from meetmind.modules.meeting.repositories.meeting import MeetingRepository


@dataclass
class Actor:
    user_id: str
    name: str
    role: Role

    @property
    def can_manage(self) -> bool:
        return self.role.can_manage


class AccessService:
    """Single place that answers 'is this user in this meeting, and as what?'"""

    def __init__(self, meeting_repository: MeetingRepository):
        self._meeting_repository = meeting_repository

    async def meeting(self, meeting_id: str) -> Meeting:
        meeting = require_found(await self._meeting_repository.get_meeting(meeting_id), "Không tìm thấy phiên họp")
        return meeting

    async def open_meeting(self, meeting_id: str) -> Meeting:
        """The meeting, as long as it is not over."""
        meeting = await self.meeting(meeting_id)
        if MeetingStatus(meeting.status).is_over:
            raise Invalid("Phiên họp đã kết thúc")
        return meeting

    async def member(self, meeting_id: str, user_id: str) -> Actor:
        part = await self._meeting_repository.get_participant(meeting_id, user_id)
        if part is None:
            raise PermissionDenied("Bạn không thuộc phiên họp này")
        return self._actor(part)

    async def manager(self, meeting_id: str, user_id: str) -> Actor:
        actor = await self.member(meeting_id, user_id)
        if not actor.can_manage:
            raise PermissionDenied("Chỉ chủ trì hoặc đồng chủ trì mới có quyền này")
        return actor

    async def host(self, meeting_id: str, user_id: str) -> Actor:
        actor = await self.member(meeting_id, user_id)
        if actor.role is not Role.HOST:
            raise PermissionDenied("Chỉ chủ trì mới có quyền này")
        return actor

    @staticmethod
    def _actor(part: Participant) -> Actor:
        return Actor(user_id=part.user_id, name=part.name, role=Role(part.role))
