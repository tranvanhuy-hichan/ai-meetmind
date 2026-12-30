from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, to_model as _to, utc_now as _now
from meetmind.modules.recording.model import Recording, RecordingStatus


class RecordingRow(Base):
    __tablename__ = "recordings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    status: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    size: Mapped[int] = mapped_column(Integer, default=0)


class RecordingRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str) -> Recording:
        row = RecordingRow(meeting_id=meeting_id, status=RecordingStatus.RECORDING)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return _to(Recording, row)

    async def get(self, recording_id: str) -> Recording | None:
        async with self._session() as s:
            row = await s.get(RecordingRow, recording_id)
        return _to(Recording, row) if row else None

    async def list_for(self, meeting_id: str) -> list[Recording]:
        """Oldest first."""
        stmt = select(RecordingRow).where(RecordingRow.meeting_id == meeting_id).order_by(RecordingRow.started_at)
        async with self._session() as s:
            rows = (await s.scalars(stmt)).all()
        return [_to(Recording, row) for row in rows]

    async def update(self, recording_id: str, **fields: object) -> None:
        async with self._session() as s:
            await s.execute(update(RecordingRow).where(RecordingRow.id == recording_id).values(**fields))
            await s.commit()

    async def delete(self, recording_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(RecordingRow).where(RecordingRow.id == recording_id))
            await s.commit()
