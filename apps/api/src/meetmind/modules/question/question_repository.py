"""The vectors of transcript sentences."""
from __future__ import annotations

from sqlalchemy import JSON, ForeignKey, String, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.infrastructure.db.sql import Base


class SegmentVectorRow(Base):
    __tablename__ = "segment_vectors"
    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.id"), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    model: Mapped[str] = mapped_column(String(64))
    vector: Mapped[list] = mapped_column(JSON)


class SqlVectorRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def load(self, meeting_id: str, model: str) -> dict[str, list[float]]:
        stmt = select(SegmentVectorRow).where(SegmentVectorRow.meeting_id == meeting_id, SegmentVectorRow.model == model)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return {row.segment_id: row.vector for row in rows}

    async def save(self, meeting_id: str, model: str, vectors: dict[str, list[float]]) -> None:
        async with self._session() as s:
            for segment_id, vector in vectors.items():
                await s.merge(SegmentVectorRow(segment_id=segment_id, meeting_id=meeting_id, model=model, vector=vector))
            await s.commit()
