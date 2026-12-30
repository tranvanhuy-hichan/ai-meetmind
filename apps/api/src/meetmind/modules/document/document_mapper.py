from __future__ import annotations

from dataclasses import asdict

from meetmind.modules.document.document_model import Document


def document_view(doc: Document) -> dict:
    """What clients are allowed to see: never the storage keys."""
    data = asdict(doc)
    data.pop("original_key")
    data.pop("pdf_key")
    return data
