from __future__ import annotations

import logging
import uuid

from meetmind.common.models import EmailMessage
from meetmind.common.ports import EmailSender
from meetmind.modules.auth.models.auth import User
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.organization.models.organization import Invitation, InviteResult
from meetmind.modules.organization.repositories.organization import OrganizationRepository

log = logging.getLogger(__name__)


class InvitationService:
    def __init__(
        self,
        organization_repository: OrganizationRepository,
        meeting_repository: MeetingRepository,
        mailer: EmailSender,
    ):
        self._organization_repository = organization_repository
        self._meeting_repository = meeting_repository
        self._mailer = mailer

    async def accept_pending(self, user: User) -> None:
        invitations = await self._organization_repository.find_invitations(user.email)
        for invitation in invitations:
            if invitation.meeting_id:
                await self._join_meeting(invitation.meeting_id, user.id)
            else:
                await self._join_org(invitation.org_id, user.id, invitation.role)
            await self._organization_repository.mark_invitation_accepted(invitation.id)

    async def remember(self, email: str, org_id: str, invited_by: str, role: str, meeting_id: str | None) -> bool:
        invitations = await self._organization_repository.find_invitations(email)
        for existing in invitations:
            if existing.org_id == org_id and existing.meeting_id == meeting_id:
                return False
        invitation = Invitation(
            id=uuid.uuid4().hex[:12],
            email=email,
            org_id=org_id,
            invited_by=invited_by,
            role=role,
            meeting_id=meeting_id,
        )
        await self._organization_repository.add_invitation(invitation)
        return True

    async def notify(self, message: EmailMessage, result: InviteResult) -> None:
        try:
            await self._mailer.send(message)
        except Exception:
            log.exception("could not send email to %s", message.to)
            result.email_failed.append(message.to)

    async def _join_org(self, org_id: str, user_id: str, role: str) -> None:
        member = await self._organization_repository.get_org_member(org_id, user_id)
        if member is None:
            await self._organization_repository.add_org_member(org_id, user_id, role)

    async def _join_meeting(self, meeting_id: str, user_id: str) -> None:
        participant = await self._meeting_repository.get_participant(meeting_id, user_id)
        if participant is None:
            await self._meeting_repository.add_participant(meeting_id, user_id, "member", None)
