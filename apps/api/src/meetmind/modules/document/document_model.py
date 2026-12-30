from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Document:
    id: str
    meeting_id: str
    uploader_id: str
    name: str
    mime: str
    size: int
    original_key: str
    pdf_key: str
    page_count: int
    allow_download: bool = False
    order_idx: int = 0
    created_at: datetime | None = None


@dataclass
class ProcessedDocument:
    pdf: bytes
    page_count: int
