from __future__ import annotations

from dataclasses import asdict

from pydantic import BaseModel

from meetmind.modules.document.models.document import Document


class DocumentPatch(BaseModel):
    allow_download: bool


def document_view(doc: Document) -> dict:
    data = asdict(doc)
    data.pop("original_key")
    data.pop("pdf_key")
    return data
