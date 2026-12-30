from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.modules.document.models.document import Document


class DocumentRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add_document(self, doc: Document) -> Document:
        async with self._session() as session:
            session.add(doc)
            await session.commit()
        return doc

    async def get_document(self, doc_id: str) -> Document | None:
        async with self._session() as session:
            document = await session.get(Document, doc_id)
        return document

    async def list_documents(self, meeting_id: str) -> list[Document]:
        statement = select(Document).where(Document.meeting_id == meeting_id).order_by(Document.order_idx)
        async with self._session() as session:
            result = await session.execute(statement)
            documents = result.scalars().all()
        return list(documents)

    async def set_allow_download(self, doc_id: str, allow_download: bool) -> None:
        statement = update(Document).where(Document.id == doc_id).values(allow_download=allow_download)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete_document(self, doc_id: str) -> None:
        statement = delete(Document).where(Document.id == doc_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()
