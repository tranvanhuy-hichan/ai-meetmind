from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now as _now
from meetmind.modules.document.models.document import Document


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


def document_from_row(row: DocumentRow) -> Document:
    return Document(
        id=row.id,
        meeting_id=row.meeting_id,
        uploader_id=row.uploader_id,
        name=row.name,
        mime=row.mime,
        size=row.size,
        original_key=row.original_key,
        pdf_key=row.pdf_key,
        page_count=row.page_count,
        allow_download=row.allow_download,
        order_idx=row.order_idx,
        created_at=row.created_at,
    )


class DocumentRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # documents
    async def add_document(self, doc: Document) -> Document:
        row = DocumentRow(
            id=doc.id,
            meeting_id=doc.meeting_id,
            uploader_id=doc.uploader_id,
            name=doc.name,
            mime=doc.mime,
            size=doc.size,
            original_key=doc.original_key,
            pdf_key=doc.pdf_key,
            page_count=doc.page_count,
            allow_download=doc.allow_download,
            order_idx=doc.order_idx,
        )
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return document_from_row(row)

    async def get_document(self, doc_id: str) -> Document | None:
        async with self._session() as s:
            row = await s.get(DocumentRow, doc_id)
        return document_from_row(row) if row else None

    async def list_documents(self, meeting_id: str) -> list[Document]:
        stmt = select(DocumentRow).where(DocumentRow.meeting_id == meeting_id).order_by(DocumentRow.order_idx)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [document_from_row(r) for r in rows]

    async def set_allow_download(self, doc_id: str, allow_download: bool) -> None:
        statement = update(DocumentRow).where(DocumentRow.id == doc_id).values(allow_download=allow_download)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete_document(self, doc_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(DocumentRow).where(DocumentRow.id == doc_id))
            await s.commit()
