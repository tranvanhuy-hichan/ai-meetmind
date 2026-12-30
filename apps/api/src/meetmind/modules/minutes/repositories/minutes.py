from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import utc_now
from meetmind.common.text import fold
from meetmind.modules.minutes.models.minutes import Minutes, MinutesRecord, MinutesRow
from meetmind.modules.minutes.schemas.minutes import minutes_from_dict, minutes_lines, minutes_to_dict


class MinutesRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def get_minutes(self, meeting_id: str) -> MinutesRecord | None:
        async with self._session() as session:
            row = await session.get(MinutesRow, meeting_id)
        if row is None:
            return None
        return _to_record(row)

    async def save_minutes(self, meeting_id: str, minutes: Minutes, status: str, updated_at: datetime | None = None) -> MinutesRecord:
        if updated_at is None:
            updated_at = utc_now()

        all_text = " \n ".join(minutes_lines(minutes))
        row = MinutesRow(
            meeting_id=meeting_id,
            data=minutes_to_dict(minutes),
            search_text=fold(all_text),
            status=status,
            updated_at=updated_at,
        )
        async with self._session() as session:
            await session.merge(row)
            await session.commit()
        return MinutesRecord(meeting_id, minutes, status, updated_at)

    async def list_untracked_minutes(self) -> list[MinutesRecord]:
        statement = select(MinutesRow).where(MinutesRow.search_text.is_(None))
        async with self._session() as session:
            result = await session.execute(statement)
            rows = result.scalars().all()
        return [_to_record(row) for row in rows]


def _to_record(row: MinutesRow) -> MinutesRecord:
    minutes = minutes_from_dict(row.data)
    return MinutesRecord(row.meeting_id, minutes, row.status, row.updated_at)
