from __future__ import annotations

from pydantic import BaseModel

from meetmind.modules.document.models.document import Document


class DocumentPatch(BaseModel):
    allow_download: bool


def document_view(doc: Document) -> dict:
    # original_key and pdf_key are storage locations and are not sent out
    return {
        "id": doc.id,
        "meeting_id": doc.meeting_id,
        "uploader_id": doc.uploader_id,
        "name": doc.name,
        "mime": doc.mime,
        "size": doc.size,
        "page_count": doc.page_count,
        "allow_download": doc.allow_download,
        "order_idx": doc.order_idx,
        "created_at": doc.created_at,
    }
