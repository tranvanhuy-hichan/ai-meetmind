from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.text import fold
from meetmind.modules.live.models.transcript import Segment, Translation


class TranscriptRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add_segment(self, seg: Segment) -> None:
        async with self._session() as session:
            seg.search_text = fold(seg.text)
            await session.merge(seg)
            await session.commit()

    async def list_segments(self, meeting_id: str) -> list[Segment]:
        statement = select(Segment).where(Segment.meeting_id == meeting_id).order_by(Segment.start_ms)
        async with self._session() as session:
            result = await session.execute(statement)
            segments = result.scalars().all()
        return list(segments)

    async def save_translation(self, tr: Translation) -> None:
        async with self._session() as session:
            await session.merge(tr)
            await session.commit()

    async def list_translations(self, meeting_id: str, lang: str) -> dict[str, Translation]:
        statement = (
            select(Translation)
            .join(Segment, Segment.id == Translation.segment_id)
            .where(Segment.meeting_id == meeting_id, Translation.target_lang == lang)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            translations = result.scalars().all()
        return {translation.segment_id: translation for translation in translations}
