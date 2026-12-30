from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, utc_now as _now
from meetmind.modules.recording.models.recording import Recording, RecordingStatus


class RecordingRow(Base):
    __tablename__ = "recordings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    status: Mapped[str] = mapped_column(String(12))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    size: Mapped[int] = mapped_column(Integer, default=0)


def recording_from_row(row: RecordingRow) -> Recording:
    return Recording(
        id=row.id,
        meeting_id=row.meeting_id,
        status=row.status,
        started_at=row.started_at,
        duration_ms=row.duration_ms,
        size=row.size,
    )


class RecordingRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str) -> Recording:
        row = RecordingRow(meeting_id=meeting_id, status=RecordingStatus.RECORDING)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return recording_from_row(row)

    async def get(self, recording_id: str) -> Recording | None:
        async with self._session() as s:
            row = await s.get(RecordingRow, recording_id)
        return recording_from_row(row) if row else None

    async def list_for(self, meeting_id: str) -> list[Recording]:
        stmt = select(RecordingRow).where(RecordingRow.meeting_id == meeting_id).order_by(RecordingRow.started_at)
        async with self._session() as s:
            rows = (await s.scalars(stmt)).all()
        return [recording_from_row(row) for row in rows]

    async def mark_saving(self, recording_id: str, duration_ms: int) -> None:
        statement = update(RecordingRow).where(RecordingRow.id == recording_id).values(status=RecordingStatus.SAVING, duration_ms=duration_ms)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def mark_ready(self, recording_id: str, size: int) -> None:
        statement = update(RecordingRow).where(RecordingRow.id == recording_id).values(status=RecordingStatus.READY, size=size)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def mark_failed(self, recording_id: str) -> None:
        statement = update(RecordingRow).where(RecordingRow.id == recording_id).values(status=RecordingStatus.FAILED)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete(self, recording_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(RecordingRow).where(RecordingRow.id == recording_id))
            await s.commit()
