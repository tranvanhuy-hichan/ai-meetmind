from __future__ import annotations

from typing import Any, Protocol

from meetmind.modules.document.document_model import Document, ProcessedDocument


class DocumentProcessor(Protocol):
    """Turns an uploaded file into a PDF and counts its pages."""

    async def process(self, filename: str, data: bytes) -> ProcessedDocument: ...


class DocumentRepository(Protocol):
    # documents
    async def add_document(self, doc: Document) -> Document: ...
    async def get_document(self, doc_id: str) -> Document | None: ...
    async def list_documents(self, meeting_id: str) -> list[Document]: ...
    async def update_document(self, doc_id: str, **fields: Any) -> None: ...
    async def delete_document(self, doc_id: str) -> None: ...
