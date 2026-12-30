from __future__ import annotations

from dataclasses import asdict

from meetmind.modules.document.models.document import Document


def document_view(doc: Document) -> dict:
    data = asdict(doc)
    data.pop("original_key")
    data.pop("pdf_key")
    return data
