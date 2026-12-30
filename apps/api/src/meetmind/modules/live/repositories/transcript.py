"""What was said, and its translations."""
from __future__ import annotations

from dataclasses import fields

from sqlalchemy import BigInteger, ForeignKey, Integer, String, Text, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, to_model as _to
from meetmind.common.text import fold
from meetmind.modules.live.models.transcript import Segment, Translation


class SegmentRow(Base):
    __tablename__ = "segments"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    speaker: Mapped[str] = mapped_column(String(120))
    participant_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int] = mapped_column(Integer)
    lang: Mapped[str] = mapped_column(String(8), default="")
    text: Mapped[str] = mapped_column(Text)
    search_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # the text, folded
    source: Mapped[str] = mapped_column(String(24), default="")
    spoken_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class TranslationRow(Base):
    __tablename__ = "translations"
    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.id"), primary_key=True)
    target_lang: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(64), default="")


class SqlTranscriptRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # transcript
    async def add_segment(self, seg: Segment) -> None:
        values = {f.name: getattr(seg, f.name) for f in fields(Segment) if f.name != "is_final"}
        async with self._session() as s:
            await s.merge(SegmentRow(**values, search_text=fold(seg.text)))
            await s.commit()

    async def list_segments(self, meeting_id: str) -> list[Segment]:
        stmt = select(SegmentRow).where(SegmentRow.meeting_id == meeting_id).order_by(SegmentRow.start_ms)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [_to(Segment, r) for r in rows]

    async def save_translation(self, tr: Translation) -> None:
        async with self._session() as s:
            await s.merge(TranslationRow(segment_id=tr.segment_id, target_lang=tr.target_lang, text=tr.text, model=tr.model))
            await s.commit()

    async def list_translations(self, meeting_id: str, lang: str) -> dict[str, Translation]:
        stmt = (
            select(TranslationRow)
            .join(SegmentRow, SegmentRow.id == TranslationRow.segment_id)
            .where(SegmentRow.meeting_id == meeting_id, TranslationRow.target_lang == lang)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return {r.segment_id: _to(Translation, r) for r in rows}
