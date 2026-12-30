from __future__ import annotations

from typing import Protocol

from meetmind.modules.document.models.document import ProcessedDocument


class DocumentProcessor(Protocol):
    async def process(self, filename: str, data: bytes) -> ProcessedDocument: ...
