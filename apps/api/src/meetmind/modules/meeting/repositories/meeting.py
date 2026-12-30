from __future__ import annotations

import secrets
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id, utc_now
from meetmind.common.text import fold
from meetmind.modules.auth.models.auth import User
from meetmind.modules.meeting.models.meeting import Meeting, MeetingStatus, Participant

ROLE_ORDER = {"host": 0, "cohost": 1, "member": 2}


class MeetingRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def create_meeting(
        self,
        org_id: str,
        owner_id: str,
        title: str,
        meet_url: str | None,
        scheduled_at,
        platform: str = "meet",
        invite_only: bool = True,
        audio_only: bool = False,
        push_to_talk: bool = False,
        same_room: bool = False,
    ) -> Meeting:
        invite_code = secrets.token_hex(4).upper()
        meeting = Meeting(
            id=new_id(),
            org_id=org_id,
            owner_id=owner_id,
            title=title,
            search_text=fold(title),
            meet_url=meet_url,
            platform=platform,
            invite_only=invite_only,
            audio_only=audio_only,
            push_to_talk=push_to_talk,
            same_room=same_room,
            scheduled_at=scheduled_at,
            invite_code=invite_code,
        )
        async with self._session() as session:
            session.add(meeting)
            await session.commit()
        return meeting

    async def get_meeting(self, meeting_id: str) -> Meeting | None:
        async with self._session() as session:
            meeting = await session.get(Meeting, meeting_id)
        return meeting

    async def get_meeting_by_code(self, code: str) -> Meeting | None:
        statement = select(Meeting).where(Meeting.invite_code == code.upper())
        async with self._session() as session:
            result = await session.execute(statement)
            meeting = result.scalar_one_or_none()
        return meeting

    async def list_meetings_by_status(self, statuses: list[str]) -> list[Meeting]:
        statement = select(Meeting).where(Meeting.status.in_(statuses))
        async with self._session() as session:
            result = await session.execute(statement)
            meetings = result.scalars().all()
        return list(meetings)

    async def claim_starting_meetings(self, start: datetime, end: datetime) -> list[Meeting]:
        is_waiting = [Meeting.status == MeetingStatus.CREATED.value, Meeting.reminded_at.is_(None)]
        planned = select(Meeting).where(*is_waiting, Meeting.scheduled_at >= start, Meeting.scheduled_at <= end)
        claimed_meetings = []
        async with self._session() as session:
            planned_result = await session.execute(planned)
            for meeting in planned_result.scalars().all():
                # the condition is checked again by the update, so only one process wins each meeting
                claim = update(Meeting).where(Meeting.id == meeting.id, *is_waiting).values(reminded_at=utc_now())
                claim_result = await session.execute(claim)
                if claim_result.rowcount == 1:
                    claimed_meetings.append(meeting)
            await session.commit()
        return claimed_meetings

    async def set_status(self, meeting_id: str, status: str) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(status=status)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_started_at(self, meeting_id: str, started_at: datetime) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(started_at=started_at)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_ended_at(self, meeting_id: str, ended_at: datetime) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(ended_at=ended_at)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def end_meeting(self, meeting_id: str, ended_at: datetime) -> None:
        statement = (
            update(Meeting)
            .where(Meeting.id == meeting_id)
            .values(status=MeetingStatus.ENDED.value, ended_at=ended_at)
        )
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_meet_url(self, meeting_id: str, meet_url: str | None) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(meet_url=meet_url)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_invite_only(self, meeting_id: str, invite_only: bool) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(invite_only=invite_only)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def reschedule(self, meeting_id: str, scheduled_at: datetime | None) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(scheduled_at=scheduled_at, reminded_at=None)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_zoom_password(self, meeting_id: str, password: str) -> None:
        statement = update(Meeting).where(Meeting.id == meeting_id).values(zoom_password=password)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_zoom_token(self, meeting_id: str, zak: str, zak_at: datetime, host_id: str) -> None:
        statement = (
            update(Meeting)
            .where(Meeting.id == meeting_id)
            .values(zoom_zak=zak, zoom_zak_at=zak_at, zoom_host_id=host_id)
        )
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def add_participant(self, meeting_id: str, user_id: str, role: str, display_lang: str | None) -> Participant:
        new_participant = Participant(meeting_id=meeting_id, user_id=user_id, role=role, display_lang=display_lang)
        async with self._session() as session:
            session.add(new_participant)
            await session.commit()
        saved_participant = await self.get_participant(meeting_id, user_id)
        return saved_participant    # type: ignore[return-value]

    async def get_participant(self, meeting_id: str, user_id: str) -> Participant | None:
        statement = (
            select(Participant, User)
            .join(User, User.id == Participant.user_id)
            .where(Participant.meeting_id == meeting_id, Participant.user_id == user_id)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            row = result.first()
        if row is None:
            return None
        participant, user = row
        return _with_name(participant, user)

    async def list_participants(self, meeting_id: str) -> list[Participant]:
        statement = (
            select(Participant, User)
            .join(User, User.id == Participant.user_id)
            .where(Participant.meeting_id == meeting_id)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            rows = result.all()
        participants = [_with_name(participant, user) for participant, user in rows]
        return sorted(participants, key=_role_then_name)

    async def set_participant_role(self, meeting_id: str, user_id: str, role: str) -> None:
        statement = (
            update(Participant)
            .where(Participant.meeting_id == meeting_id, Participant.user_id == user_id)
            .values(role=role)
        )
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_participant_language(self, meeting_id: str, user_id: str, display_lang: str | None) -> None:
        statement = (
            update(Participant)
            .where(Participant.meeting_id == meeting_id, Participant.user_id == user_id)
            .values(display_lang=display_lang)
        )
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()


def _with_name(participant: Participant, user: User) -> Participant:
    participant.name = user.name
    participant.email = user.email
    return participant


def _role_then_name(participant: Participant) -> tuple[int, str]:
    rank = ROLE_ORDER.get(participant.role, 3)
    return rank, participant.name.lower()
