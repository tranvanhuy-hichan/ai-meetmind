from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.modules.question.models.question import SegmentVector


class VectorRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def load(self, meeting_id: str, model: str) -> dict[str, list[float]]:
        stmt = select(SegmentVector).where(SegmentVector.meeting_id == meeting_id, SegmentVector.model == model)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return {row.segment_id: row.vector for row in rows}

    async def save(self, meeting_id: str, model: str, vectors: dict[str, list[float]]) -> None:
        async with self._session() as s:
            for segment_id, vector in vectors.items():
                await s.merge(SegmentVector(segment_id=segment_id, meeting_id=meeting_id, model=model, vector=vector))
            await s.commit()
