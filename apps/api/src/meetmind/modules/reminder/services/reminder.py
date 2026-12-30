from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from meetmind.common.dates import LOCAL_TIME
from meetmind.common.mail import meeting_reminder_mail, task_reminder_mail
from meetmind.common.models import EmailMessage
from meetmind.common.ports import EmailSender
from meetmind.modules.guest.models.guest import is_guest
from meetmind.modules.meeting.models.meeting import Meeting
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.organization.repositories.organization import OrganizationRepository
from meetmind.modules.organization.services.organization import login_link
from meetmind.modules.task.models.task import Task
from meetmind.modules.task.repositories.task import TaskRepository

log = logging.getLogger(__name__)

CHECK_EVERY_S = 60
BEFORE_MEETING = timedelta(minutes=15)
TASK_HOURS = range(8, 20)    # nobody wants a mail about a task at midnight


class ReminderService:
    def __init__(
        self,
        organization_repository: OrganizationRepository,
        meeting_repository: MeetingRepository,
        tasks: TaskRepository,
        mailer: EmailSender,
        app_url: str,
    ):
        self._organization_repository = organization_repository
        self._meeting_repository = meeting_repository
        self._tasks = tasks
        self._mailer = mailer
        self._app_url = app_url

    async def run(self) -> None:
        while True:
            try:
                await self.send_due(datetime.now(timezone.utc))
            except Exception:
                log.exception("could not send the reminders")
            await asyncio.sleep(CHECK_EVERY_S)

    async def send_due(self, now: datetime) -> None:
        await self._send_meeting_reminders(now)
        await self._send_task_reminders(now)

    async def _send_meeting_reminders(self, now: datetime) -> None:
        latest_start = now + BEFORE_MEETING
        meetings = await self._meeting_repository.claim_starting_meetings(now, latest_start)
        for meeting in meetings:
            await self._remind_of_meeting(meeting)

    async def _send_task_reminders(self, now: datetime) -> None:
        local_now = now.astimezone(LOCAL_TIME)
        if local_now.hour not in TASK_HOURS:
            return

        today = local_now.date()
        tomorrow = today + timedelta(days=1)
        tasks = await self._tasks.claim_due(today, tomorrow)
        for task in tasks:
            await self._remind_of_task(task)

    async def _remind_of_meeting(self, meeting: Meeting) -> None:
        emails = await self._emails_of(meeting)
        for email in emails:
            link = login_link(self._app_url, email, f"/meetings/{meeting.id}")
            mail = meeting_reminder_mail(email, meeting.title, meeting.scheduled_at, link)
            await self._send(mail)

    async def _remind_of_task(self, task: Task) -> None:
        owner = await self._organization_repository.get_user(task.owner_id or "")
        meeting = await self._meeting_repository.get_meeting(task.meeting_id)
        if owner is None or meeting is None:
            return
        participant = await self._meeting_repository.get_participant(meeting.id, owner.id)
        if participant is None:
            return

        link = login_link(self._app_url, owner.email, "/tasks")
        mail = task_reminder_mail(owner.email, task.task, meeting.title, task.due_on, link)
        await self._send(mail)

    async def _emails_of(self, meeting: Meeting) -> list[str]:
        participants = await self._meeting_repository.list_participants(meeting.id)
        emails = [participant.email for participant in participants]

        invitations = await self._organization_repository.list_invitations(meeting.org_id)
        for invitation in invitations:
            if invitation.meeting_id == meeting.id:
                emails.append(invitation.email)

        unique_emails = []
        for email in emails:
            if email not in unique_emails:
                unique_emails.append(email)
        return unique_emails

    async def _send(self, message: EmailMessage) -> None:
        if is_guest(message.to):
            return
        try:
            await self._mailer.send(message)
        except Exception:
            log.exception("could not send a reminder")
