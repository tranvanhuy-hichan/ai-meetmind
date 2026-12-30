from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id
from meetmind.modules.recording.models.recording import Recording, RecordingStatus


class RecordingRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str) -> Recording:
        recording = Recording(id=new_id(), meeting_id=meeting_id, status=RecordingStatus.RECORDING)
        async with self._session() as session:
            session.add(recording)
            await session.commit()
        return recording

    async def get(self, recording_id: str) -> Recording | None:
        async with self._session() as session:
            recording = await session.get(Recording, recording_id)
        return recording

    async def list_for(self, meeting_id: str) -> list[Recording]:
        statement = select(Recording).where(Recording.meeting_id == meeting_id).order_by(Recording.started_at)
        async with self._session() as session:
            result = await session.scalars(statement)
            recordings = result.all()
        return list(recordings)

    async def mark_saving(self, recording_id: str, duration_ms: int) -> None:
        statement = (
            update(Recording)
            .where(Recording.id == recording_id)
            .values(status=RecordingStatus.SAVING, duration_ms=duration_ms)
        )
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def mark_ready(self, recording_id: str, size: int) -> None:
        statement = update(Recording).where(Recording.id == recording_id).values(status=RecordingStatus.READY, size=size)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def mark_failed(self, recording_id: str) -> None:
        statement = update(Recording).where(Recording.id == recording_id).values(status=RecordingStatus.FAILED)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete(self, recording_id: str) -> None:
        statement = delete(Recording).where(Recording.id == recording_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()
