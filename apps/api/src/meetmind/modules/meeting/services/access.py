from __future__ import annotations

from dataclasses import dataclass

from meetmind.common.errors import Invalid, NotFound, PermissionDenied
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
    def __init__(self, meeting_repository: MeetingRepository):
        self._meeting_repository = meeting_repository

    async def get_meeting(self, meeting_id: str) -> Meeting:
        meeting = await self._meeting_repository.get_meeting(meeting_id)
        if meeting is None:
            raise NotFound("Không tìm thấy phiên họp")
        return meeting

    async def get_open_meeting(self, meeting_id: str) -> Meeting:
        meeting = await self.get_meeting(meeting_id)
        status = MeetingStatus(meeting.status)
        if status.is_over:
            raise Invalid("Phiên họp đã kết thúc")
        return meeting

    async def require_member(self, meeting_id: str, user_id: str) -> Actor:
        participant = await self._meeting_repository.get_participant(meeting_id, user_id)
        if participant is None:
            raise PermissionDenied("Bạn không thuộc phiên họp này")
        return self._to_actor(participant)

    async def require_manager(self, meeting_id: str, user_id: str) -> Actor:
        actor = await self.require_member(meeting_id, user_id)
        if not actor.can_manage:
            raise PermissionDenied("Chỉ chủ trì hoặc đồng chủ trì mới có quyền này")
        return actor

    async def require_host(self, meeting_id: str, user_id: str) -> Actor:
        actor = await self.require_member(meeting_id, user_id)
        if actor.role is not Role.HOST:
            raise PermissionDenied("Chỉ chủ trì mới có quyền này")
        return actor

    @staticmethod
    def _to_actor(participant: Participant) -> Actor:
        role = Role(participant.role)
        return Actor(user_id=participant.user_id, name=participant.name, role=role)
