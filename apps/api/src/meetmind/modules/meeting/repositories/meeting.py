"""Meetings and who is in them."""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, false, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, save, to_model as _to, update_where, utc_now as _now
from meetmind.common.text import fold
from meetmind.modules.auth.repository import UserRow
from meetmind.modules.meeting.models.meeting import Meeting, MeetingStatus, Participant


class MeetingRow(Base):
    __tablename__ = "meetings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    search_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # the title, folded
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
        row = await save(
            self._session,
            MeetingRow(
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
        )
        return _to(Meeting, row)

    async def get_meeting(self, meeting_id: str) -> Meeting | None:
        async with self._session() as s:
            row = await s.get(MeetingRow, meeting_id)
        return _to(Meeting, row) if row else None

    async def get_meeting_by_code(self, code: str) -> Meeting | None:
        async with self._session() as s:
            row = (
                await s.execute(select(MeetingRow).where(MeetingRow.invite_code == code.upper()))
            ).scalar_one_or_none()
        return _to(Meeting, row) if row else None

    async def list_meetings_by_status(self, statuses: list[str]) -> list[Meeting]:
        async with self._session() as s:
            rows = (await s.execute(select(MeetingRow).where(MeetingRow.status.in_(statuses)))).scalars().all()
        return [_to(Meeting, r) for r in rows]

    async def claim_starting_meetings(self, start: datetime, end: datetime) -> list[Meeting]:
        """Meetings planned in that range and not reminded of yet. Each is returned only once, to one process."""
        is_waiting = [MeetingRow.status == MeetingStatus.CREATED.value, MeetingRow.reminded_at.is_(None)]
        planned = select(MeetingRow).where(*is_waiting, MeetingRow.scheduled_at >= start, MeetingRow.scheduled_at <= end)
        claimed = []
        async with self._session() as s:
            for row in (await s.execute(planned)).scalars().all():
                # the condition is checked again by the update, so only one process wins each meeting
                won = await s.execute(update(MeetingRow).where(MeetingRow.id == row.id, *is_waiting).values(reminded_at=_now()))
                if won.rowcount == 1:
                    claimed.append(_to(Meeting, row))
            await s.commit()
        return claimed

    async def update_meeting(self, meeting_id: str, **fields_: Any) -> None:
        await update_where(self._session, MeetingRow, [MeetingRow.id == meeting_id], fields_)

    # participants
    async def add_participant(self, meeting_id: str, user_id: str, role: str, display_lang: str | None) -> Participant:
        await save(self._session, ParticipantRow(meeting_id=meeting_id, user_id=user_id, role=role, display_lang=display_lang))
        return await self.get_participant(meeting_id, user_id)  # type: ignore[return-value]

    async def get_participant(self, meeting_id: str, user_id: str) -> Participant | None:
        stmt = (
            select(ParticipantRow, UserRow)
            .join(UserRow, UserRow.id == ParticipantRow.user_id)
            .where(ParticipantRow.meeting_id == meeting_id, ParticipantRow.user_id == user_id)
        )
        async with self._session() as s:
            result = (await s.execute(stmt)).first()
        return _to(Participant, result[0], name=result[1].name, email=result[1].email) if result else None

    async def list_participants(self, meeting_id: str) -> list[Participant]:
        stmt = (
            select(ParticipantRow, UserRow)
            .join(UserRow, UserRow.id == ParticipantRow.user_id)
            .where(ParticipantRow.meeting_id == meeting_id)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        parts = [_to(Participant, p, name=u.name, email=u.email) for p, u in rows]
        order = {"host": 0, "cohost": 1, "member": 2}
        return sorted(parts, key=lambda p: (order.get(p.role, 3), p.name.lower()))

    async def update_participant(self, meeting_id: str, user_id: str, **fields_: Any) -> None:
        await update_where(
            self._session,
            ParticipantRow,
            [ParticipantRow.meeting_id == meeting_id, ParticipantRow.user_id == user_id],
            fields_,
        )
