from __future__ import annotations

import logging
import uuid

from meetmind.common.models import EmailMessage
from meetmind.common.ports import EmailSender
from meetmind.modules.auth.model import User
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.organization.models.organization import Invitation, InviteResult
from meetmind.modules.organization.repositories.organization import OrganizationRepository

log = logging.getLogger(__name__)


class InvitationService:
    """Shared by organizations and meetings: grant access now, or remember it for the first sign-in."""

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
        """Called after every sign-in: turn invitations sent to this address into real access."""
        for inv in await self._organization_repository.find_invitations(user.email):
            if inv.meeting_id:
                if await self._meeting_repository.get_participant(inv.meeting_id, user.id) is None:
                    await self._meeting_repository.add_participant(inv.meeting_id, user.id, "member", None)
            elif await self._organization_repository.get_org_member(inv.org_id, user.id) is None:
                await self._organization_repository.add_org_member(inv.org_id, user.id, inv.role)
            await self._organization_repository.mark_invitation_accepted(inv.id)

    async def remember(self, email: str, org_id: str, invited_by: str, role: str, meeting_id: str | None) -> bool:
        """Stores a pending invitation unless an identical one is already waiting. True if new."""
        for existing in await self._organization_repository.find_invitations(email):
            if existing.org_id == org_id and existing.meeting_id == meeting_id:
                return False
        await self._organization_repository.add_invitation(
            Invitation(id=uuid.uuid4().hex[:12], email=email, org_id=org_id, invited_by=invited_by, role=role, meeting_id=meeting_id)
        )
        return True

    async def notify(self, message: EmailMessage, result: InviteResult) -> None:
        try:
            await self._mailer.send(message)
        except Exception:
            log.exception("could not send email to %s", message.to)
            result.email_failed.append(message.to)
