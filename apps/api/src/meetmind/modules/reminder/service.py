from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from meetmind.common.dates import LOCAL_TIME
from meetmind.common.mail import meeting_reminder_mail, task_reminder_mail
from meetmind.common.models import EmailMessage
from meetmind.common.ports import EmailSender
from meetmind.modules.guest.model import is_guest
from meetmind.modules.meeting.models.meeting import Meeting
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.organization.repositories.organization import OrganizationRepository
from meetmind.modules.organization.services.organization import login_link
from meetmind.modules.task.model import Task
from meetmind.modules.task.repository import TaskRepository

log = logging.getLogger(__name__)

CHECK_EVERY_S = 60
BEFORE_MEETING = timedelta(minutes=15)
TASK_HOURS = range(8, 20)  # nobody wants a mail about a task at midnight


class ReminderService:
    """Emails before a planned meeting starts and the day before a task is due.

    Every API process runs this. What is due is claimed in the database first, so each mail is sent by one of them;
    a process that dies in between loses that mail rather than sending it twice."""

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
        for meeting in await self._meeting_repository.claim_starting_meetings(now, now + BEFORE_MEETING):
            await self._remind_of_meeting(meeting)
        local_now = now.astimezone(LOCAL_TIME)
        if local_now.hour in TASK_HOURS:
            today = local_now.date()
            for task in await self._tasks.claim_due(today, today + timedelta(days=1)):
                await self._remind_of_task(task)

    async def _remind_of_meeting(self, meeting: Meeting) -> None:
        participants = await self._meeting_repository.list_participants(meeting.id)
        invited = [i.email for i in await self._organization_repository.list_invitations(meeting.org_id) if i.meeting_id == meeting.id]
        for email in dict.fromkeys([*[p.email for p in participants], *invited]):
            link = login_link(self._app_url, email, f"/meetings/{meeting.id}")
            await self._send(meeting_reminder_mail(email, meeting.title, meeting.scheduled_at, link))

    async def _remind_of_task(self, task: Task) -> None:
        owner = await self._organization_repository.get_user(task.owner_id or "")
        meeting = await self._meeting_repository.get_meeting(task.meeting_id)
        if owner is None or meeting is None or await self._meeting_repository.get_participant(meeting.id, owner.id) is None:
            return
        link = login_link(self._app_url, owner.email, "/tasks")
        await self._send(task_reminder_mail(owner.email, task.task, meeting.title, task.due_on, link))

    async def _send(self, message: EmailMessage) -> None:
        if is_guest(message.to):
            return
        try:
            await self._mailer.send(message)
        except Exception:
            log.exception("could not send a reminder")
