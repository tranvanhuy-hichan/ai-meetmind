from __future__ import annotations

from typing import Protocol

from meetmind.modules.document.document_model import ProcessedDocument


class DocumentProcessor(Protocol):
    """Turns an uploaded file into a PDF and counts its pages."""

    async def process(self, filename: str, data: bytes) -> ProcessedDocument: ...
