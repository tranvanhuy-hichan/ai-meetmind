from __future__ import annotations

import secrets

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id, utc_now as _now
from meetmind.common.text import fold
from meetmind.modules.auth.models.auth import User
from meetmind.modules.meeting.models.meeting import Meeting, MeetingStatus, Participant


def _with_name(row: Participant, user: User) -> Participant:
    row.name = user.name
    row.email = user.email
    return row


class MeetingRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # meetings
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
        row = Meeting(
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
            invite_code=secrets.token_hex(4).upper(),
        )
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return row

    async def get_meeting(self, meeting_id: str) -> Meeting | None:
        async with self._session() as s:
            row = await s.get(Meeting, meeting_id)
        return row if row else None

    async def get_meeting_by_code(self, code: str) -> Meeting | None:
        async with self._session() as s:
            row = (
                await s.execute(select(Meeting).where(Meeting.invite_code == code.upper()))
            ).scalar_one_or_none()
        return row if row else None

    async def list_meetings_by_status(self, statuses: list[str]) -> list[Meeting]:
        async with self._session() as s:
            rows = (await s.execute(select(Meeting).where(Meeting.status.in_(statuses)))).scalars().all()
        return [r for r in rows]

    async def claim_starting_meetings(self, start: datetime, end: datetime) -> list[Meeting]:
        is_waiting = [Meeting.status == MeetingStatus.CREATED.value, Meeting.reminded_at.is_(None)]
        planned = select(Meeting).where(*is_waiting, Meeting.scheduled_at >= start, Meeting.scheduled_at <= end)
        claimed = []
        async with self._session() as s:
            for row in (await s.execute(planned)).scalars().all():
                # the condition is checked again by the update, so only one process wins each meeting
                won = await s.execute(update(Meeting).where(Meeting.id == row.id, *is_waiting).values(reminded_at=_now()))
                if won.rowcount == 1:
                    claimed.append(row)
            await s.commit()
        return claimed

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
        statement = update(Meeting).where(Meeting.id == meeting_id).values(status=MeetingStatus.ENDED.value, ended_at=ended_at)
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
        statement = update(Meeting).where(Meeting.id == meeting_id).values(zoom_zak=zak, zoom_zak_at=zak_at, zoom_host_id=host_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    # participants
    async def add_participant(self, meeting_id: str, user_id: str, role: str, display_lang: str | None) -> Participant:
        row = Participant(meeting_id=meeting_id, user_id=user_id, role=role, display_lang=display_lang)
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return await self.get_participant(meeting_id, user_id)    # type: ignore[return-value]

    async def get_participant(self, meeting_id: str, user_id: str) -> Participant | None:
        stmt = (
            select(Participant, User)
            .join(User, User.id == Participant.user_id)
            .where(Participant.meeting_id == meeting_id, Participant.user_id == user_id)
        )
        async with self._session() as s:
            result = (await s.execute(stmt)).first()
        return _with_name(result[0], result[1]) if result else None

    async def list_participants(self, meeting_id: str) -> list[Participant]:
        stmt = (
            select(Participant, User)
            .join(User, User.id == Participant.user_id)
            .where(Participant.meeting_id == meeting_id)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        parts = [_with_name(p, u) for p, u in rows]
        order = {"host": 0, "cohost": 1, "member": 2}
        return sorted(parts, key=lambda p: (order.get(p.role, 3), p.name.lower()))

    async def set_participant_role(self, meeting_id: str, user_id: str, role: str) -> None:
        statement = update(Participant).where(
            Participant.meeting_id == meeting_id,
            Participant.user_id == user_id,
        ).values(role=role)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_participant_language(self, meeting_id: str, user_id: str, display_lang: str | None) -> None:
        statement = update(Participant).where(
            Participant.meeting_id == meeting_id,
            Participant.user_id == user_id,
        ).values(display_lang=display_lang)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()
