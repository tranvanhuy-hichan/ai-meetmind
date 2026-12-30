from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import utc_now as _now
from meetmind.common.text import fold
from meetmind.modules.minutes.schemas.minutes import minutes_from_dict, minutes_lines, minutes_to_dict
from meetmind.modules.minutes.models.minutes import Minutes, MinutesRecord, MinutesRow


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
        async with self._session() as s:
            rows = (await s.execute(select(MinutesRow).where(MinutesRow.search_text.is_(None)))).scalars().all()
        return [MinutesRecord(r.meeting_id, minutes_from_dict(r.data), r.status, r.updated_at) for r in rows]
