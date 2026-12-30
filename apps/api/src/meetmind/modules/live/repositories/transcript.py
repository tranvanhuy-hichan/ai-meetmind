from __future__ import annotations

from sqlalchemy import BigInteger, ForeignKey, Integer, String, Text, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base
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
    search_text: Mapped[str | None] = mapped_column(Text, nullable=True)    # the text, folded
    source: Mapped[str] = mapped_column(String(24), default="")
    spoken_at_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class TranslationRow(Base):
    __tablename__ = "translations"
    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.id"), primary_key=True)
    target_lang: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(64), default="")


def segment_from_row(row: SegmentRow) -> Segment:
    return Segment(
        id=row.id,
        meeting_id=row.meeting_id,
        speaker=row.speaker,
        start_ms=row.start_ms,
        end_ms=row.end_ms,
        text=row.text,
        lang=row.lang,
        participant_id=row.participant_id,
        source=row.source,
        spoken_at_ms=row.spoken_at_ms,
    )


def translation_from_row(row: TranslationRow) -> Translation:
    return Translation(
        segment_id=row.segment_id,
        target_lang=row.target_lang,
        text=row.text,
        model=row.model,
    )


class TranscriptRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # transcript
    async def add_segment(self, seg: Segment) -> None:
        async with self._session() as s:
            await s.merge(SegmentRow(id=seg.id, meeting_id=seg.meeting_id, speaker=seg.speaker, start_ms=seg.start_ms, end_ms=seg.end_ms, text=seg.text, lang=seg.lang, participant_id=seg.participant_id, source=seg.source, spoken_at_ms=seg.spoken_at_ms, search_text=fold(seg.text)))
            await s.commit()

    async def list_segments(self, meeting_id: str) -> list[Segment]:
        stmt = select(SegmentRow).where(SegmentRow.meeting_id == meeting_id).order_by(SegmentRow.start_ms)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [segment_from_row(r) for r in rows]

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
        return {r.segment_id: translation_from_row(r) for r in rows}
