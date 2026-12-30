"""Minutes of meetings."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now as _now
from meetmind.common.text import fold
from meetmind.modules.minutes.mappers.minutes import minutes_from_dict, minutes_lines, minutes_to_dict
from meetmind.modules.minutes.models.minutes import Minutes, MinutesRecord


class MinutesRow(Base):
    __tablename__ = "minutes"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    search_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # every line, folded; NULL = not tracked yet
    status: Mapped[str] = mapped_column(String(8), default="draft")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class MinutesRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # minutes
    async def get_minutes(self, meeting_id: str) -> MinutesRecord | None:
        async with self._session() as s:
            row = await s.get(MinutesRow, meeting_id)
        if row is None:
            return None
        return MinutesRecord(meeting_id, minutes_from_dict(row.data), row.status, row.updated_at)

    async def save_minutes(self, meeting_id: str, minutes: Minutes, status: str, updated_at: datetime | None = None) -> MinutesRecord:
        now = updated_at or _now()
        async with self._session() as s:
            search_text = fold(" \n ".join(minutes_lines(minutes)))
            await s.merge(
                MinutesRow(meeting_id=meeting_id, data=minutes_to_dict(minutes), search_text=search_text, status=status, updated_at=now)
            )
            await s.commit()
        return MinutesRecord(meeting_id, minutes, status, now)

    async def list_untracked_minutes(self) -> list[MinutesRecord]:
        """Minutes from before tasks and search existed: they have to be saved once more."""
        async with self._session() as s:
            rows = (await s.execute(select(MinutesRow).where(MinutesRow.search_text.is_(None)))).scalars().all()
        return [MinutesRecord(r.meeting_id, minutes_from_dict(r.data), r.status, r.updated_at) for r in rows]
