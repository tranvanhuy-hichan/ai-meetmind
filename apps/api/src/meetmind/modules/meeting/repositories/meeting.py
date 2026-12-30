from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, false, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, utc_now as _now
from meetmind.common.text import fold
from meetmind.modules.auth.repositories.auth import UserRow
from meetmind.modules.meeting.models.meeting import Meeting, MeetingStatus, Participant


class MeetingRow(Base):
    __tablename__ = "meetings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    search_text: Mapped[str | None] = mapped_column(Text, nullable=True)    # the title, folded
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    meet_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    platform: Mapped[str] = mapped_column(String(12), default="meet", server_default="meet")
    invite_only: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    audio_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    push_to_talk: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    same_room: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    zoom_password: Mapped[str | None] = mapped_column(String(64), nullable=True)
    zoom_zak: Mapped[str | None] = mapped_column(Text, nullable=True)
    zoom_zak_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    zoom_host_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="created")
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ParticipantRow(Base):
    __tablename__ = "participants"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    display_lang: Mapped[str | None] = mapped_column(String(8), nullable=True)


def meeting_from_row(row: MeetingRow) -> Meeting:
    return Meeting(
        id=row.id,
        org_id=row.org_id,
        title=row.title,
        owner_id=row.owner_id,
        invite_code=row.invite_code,
        meet_url=row.meet_url,
        platform=row.platform,
        invite_only=row.invite_only,
        audio_only=row.audio_only,
        push_to_talk=row.push_to_talk,
        same_room=row.same_room,
        zoom_password=row.zoom_password,
        zoom_zak=row.zoom_zak,
        zoom_zak_at=row.zoom_zak_at,
        zoom_host_id=row.zoom_host_id,
        status=row.status,
        scheduled_at=row.scheduled_at,
        reminded_at=row.reminded_at,
        started_at=row.started_at,
        ended_at=row.ended_at,
        created_at=row.created_at,
    )


def participant_from_row(row: ParticipantRow, name: str, email: str) -> Participant:
    return Participant(
        meeting_id=row.meeting_id,
        user_id=row.user_id,
        role=row.role,
        display_lang=row.display_lang,
        name=name,
        email=email,
    )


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
        row = MeetingRow(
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
        return meeting_from_row(row)

    async def get_meeting(self, meeting_id: str) -> Meeting | None:
        async with self._session() as s:
            row = await s.get(MeetingRow, meeting_id)
        return meeting_from_row(row) if row else None

    async def get_meeting_by_code(self, code: str) -> Meeting | None:
        async with self._session() as s:
            row = (
                await s.execute(select(MeetingRow).where(MeetingRow.invite_code == code.upper()))
            ).scalar_one_or_none()
        return meeting_from_row(row) if row else None

    async def list_meetings_by_status(self, statuses: list[str]) -> list[Meeting]:
        async with self._session() as s:
            rows = (await s.execute(select(MeetingRow).where(MeetingRow.status.in_(statuses)))).scalars().all()
        return [meeting_from_row(r) for r in rows]

    async def claim_starting_meetings(self, start: datetime, end: datetime) -> list[Meeting]:
        is_waiting = [MeetingRow.status == MeetingStatus.CREATED.value, MeetingRow.reminded_at.is_(None)]
        planned = select(MeetingRow).where(*is_waiting, MeetingRow.scheduled_at >= start, MeetingRow.scheduled_at <= end)
        claimed = []
        async with self._session() as s:
            for row in (await s.execute(planned)).scalars().all():
                # the condition is checked again by the update, so only one process wins each meeting
                won = await s.execute(update(MeetingRow).where(MeetingRow.id == row.id, *is_waiting).values(reminded_at=_now()))
                if won.rowcount == 1:
                    claimed.append(meeting_from_row(row))
            await s.commit()
        return claimed

    async def set_status(self, meeting_id: str, status: str) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(status=status)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_started_at(self, meeting_id: str, started_at: datetime) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(started_at=started_at)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_ended_at(self, meeting_id: str, ended_at: datetime) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(ended_at=ended_at)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def end_meeting(self, meeting_id: str, ended_at: datetime) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(status=MeetingStatus.ENDED.value, ended_at=ended_at)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_meet_url(self, meeting_id: str, meet_url: str | None) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(meet_url=meet_url)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_invite_only(self, meeting_id: str, invite_only: bool) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(invite_only=invite_only)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def reschedule(self, meeting_id: str, scheduled_at: datetime | None) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(scheduled_at=scheduled_at, reminded_at=None)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_zoom_password(self, meeting_id: str, password: str) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(zoom_password=password)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_zoom_token(self, meeting_id: str, zak: str, zak_at: datetime, host_id: str) -> None:
        statement = update(MeetingRow).where(MeetingRow.id == meeting_id).values(zoom_zak=zak, zoom_zak_at=zak_at, zoom_host_id=host_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    # participants
    async def add_participant(self, meeting_id: str, user_id: str, role: str, display_lang: str | None) -> Participant:
        row = ParticipantRow(meeting_id=meeting_id, user_id=user_id, role=role, display_lang=display_lang)
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return await self.get_participant(meeting_id, user_id)    # type: ignore[return-value]

    async def get_participant(self, meeting_id: str, user_id: str) -> Participant | None:
        stmt = (
            select(ParticipantRow, UserRow)
            .join(UserRow, UserRow.id == ParticipantRow.user_id)
            .where(ParticipantRow.meeting_id == meeting_id, ParticipantRow.user_id == user_id)
        )
        async with self._session() as s:
            result = (await s.execute(stmt)).first()
        return participant_from_row(result[0], result[1].name, result[1].email) if result else None

    async def list_participants(self, meeting_id: str) -> list[Participant]:
        stmt = (
            select(ParticipantRow, UserRow)
            .join(UserRow, UserRow.id == ParticipantRow.user_id)
            .where(ParticipantRow.meeting_id == meeting_id)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        parts = [participant_from_row(p, u.name, u.email) for p, u in rows]
        order = {"host": 0, "cohost": 1, "member": 2}
        return sorted(parts, key=lambda p: (order.get(p.role, 3), p.name.lower()))

    async def set_participant_role(self, meeting_id: str, user_id: str, role: str) -> None:
        statement = update(ParticipantRow).where(
            ParticipantRow.meeting_id == meeting_id,
            ParticipantRow.user_id == user_id,
        ).values(role=role)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def set_participant_language(self, meeting_id: str, user_id: str, display_lang: str | None) -> None:
        statement = update(ParticipantRow).where(
            ParticipantRow.meeting_id == meeting_id,
            ParticipantRow.user_id == user_id,
        ).values(display_lang=display_lang)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()
