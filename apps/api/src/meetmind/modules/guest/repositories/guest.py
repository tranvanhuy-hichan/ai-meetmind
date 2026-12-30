from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, utc_now as _now
from meetmind.modules.guest.models.guest import GuestRequest, GuestStatus


class GuestLinkRow(Base):
    __tablename__ = "guest_links"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)


class GuestRequestRow(Base):
    __tablename__ = "guest_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    secret_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12))
    user_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def guest_request_from_row(row: GuestRequestRow) -> GuestRequest:
    return GuestRequest(
        id=row.id,
        meeting_id=row.meeting_id,
        name=row.name,
        secret_hash=row.secret_hash,
        status=row.status,
        user_id=row.user_id,
    )


class GuestRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def link(self, meeting_id: str) -> str | None:
        async with self._session() as s:
            row = await s.get(GuestLinkRow, meeting_id)
        return row.code if row else None

    async def meeting_of(self, code: str) -> str | None:
        stmt = select(GuestLinkRow.meeting_id).where(GuestLinkRow.code == code)
        async with self._session() as s:
            return (await s.execute(stmt)).scalar_one_or_none()

    async def set_link(self, meeting_id: str, code: str) -> None:
        async with self._session() as s:
            await s.merge(GuestLinkRow(meeting_id=meeting_id, code=code))
            await s.commit()

    async def remove_link(self, meeting_id: str) -> None:
        waiting = GuestRequestRow.status == GuestStatus.PENDING.value
        async with self._session() as s:
            await s.execute(delete(GuestLinkRow).where(GuestLinkRow.meeting_id == meeting_id))
            await s.execute(
                update(GuestRequestRow)
                .where(GuestRequestRow.meeting_id == meeting_id, waiting)
                .values(status=GuestStatus.REJECTED.value)
            )
            await s.commit()

    async def add_request(self, meeting_id: str, name: str, secret_hash: str) -> GuestRequest:
        row = GuestRequestRow(meeting_id=meeting_id, name=name, secret_hash=secret_hash, status=GuestStatus.PENDING.value)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return guest_request_from_row(row)

    async def get_request(self, request_id: str) -> GuestRequest | None:
        async with self._session() as s:
            row = await s.get(GuestRequestRow, request_id)
        return guest_request_from_row(row) if row else None

    async def requests(self, meeting_id: str) -> list[GuestRequest]:
        stmt = select(GuestRequestRow).where(GuestRequestRow.meeting_id == meeting_id).order_by(GuestRequestRow.created_at)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [guest_request_from_row(row) for row in rows]

    async def decide(self, request_id: str, status: str, user_id: str | None) -> None:
        async with self._session() as s:
            await s.execute(update(GuestRequestRow).where(GuestRequestRow.id == request_id).values(status=status, user_id=user_id))
            await s.commit()
