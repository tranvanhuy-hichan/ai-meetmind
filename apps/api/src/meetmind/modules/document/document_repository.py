"""Documents shared in a meeting."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, save, to_model as _to, update_where, utc_now as _now
from meetmind.modules.document.document_model import Document


class DocumentRow(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    uploader_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer)
    original_key: Mapped[str] = mapped_column(String(500))
    pdf_key: Mapped[str] = mapped_column(String(500))
    page_count: Mapped[int] = mapped_column(Integer)
    allow_download: Mapped[bool] = mapped_column(Boolean, default=False)
    order_idx: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SqlDocumentRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # documents
    async def add_document(self, doc: Document) -> Document:
        values = {f.name: getattr(doc, f.name) for f in fields(Document) if f.name != "created_at"}
        row = await save(self._session, DocumentRow(**values))
        return _to(Document, row)

    async def get_document(self, doc_id: str) -> Document | None:
        async with self._session() as s:
            row = await s.get(DocumentRow, doc_id)
        return _to(Document, row) if row else None

    async def list_documents(self, meeting_id: str) -> list[Document]:
        stmt = select(DocumentRow).where(DocumentRow.meeting_id == meeting_id).order_by(DocumentRow.order_idx)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [_to(Document, r) for r in rows]

    async def update_document(self, doc_id: str, **fields_: Any) -> None:
        await update_where(self._session, DocumentRow, [DocumentRow.id == doc_id], fields_)

    async def delete_document(self, doc_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(DocumentRow).where(DocumentRow.id == doc_id))
            await s.commit()
