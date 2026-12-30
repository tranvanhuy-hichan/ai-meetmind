from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.text import fold
from meetmind.modules.live.models.transcript import Segment, Translation


class TranscriptRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # transcript
    async def add_segment(self, seg: Segment) -> None:
        async with self._session() as s:
            seg.search_text = fold(seg.text)
            await s.merge(seg)
            await s.commit()

    async def list_segments(self, meeting_id: str) -> list[Segment]:
        stmt = select(Segment).where(Segment.meeting_id == meeting_id).order_by(Segment.start_ms)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [r for r in rows]

    async def save_translation(self, tr: Translation) -> None:
        async with self._session() as s:
            await s.merge(tr)
            await s.commit()

    async def list_translations(self, meeting_id: str, lang: str) -> dict[str, Translation]:
        stmt = (
            select(Translation)
            .join(Segment, Segment.id == Translation.segment_id)
            .where(Segment.meeting_id == meeting_id, Translation.target_lang == lang)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return {r.segment_id: r for r in rows}
