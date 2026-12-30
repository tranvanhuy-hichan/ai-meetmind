from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Response, UploadFile

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.document.schemas.document import DocumentPatch, document_view


router = APIRouter(prefix="/api", tags=["documents"])


@router.post("/meetings/{meeting_id}/documents", status_code=201)
async def upload_document(meeting_id: str, file: UploadFile, user: CurrentUser, c: AppContainer) -> dict:
    max_bytes = c.settings.max_upload_mb * 1024 * 1024
    # one byte more than allowed, so that the service can tell the file is too large
    data = await file.read(max_bytes + 1)

    filename = file.filename or ""
    mime = file.content_type or ""
    document = await c.documents.upload(meeting_id, user.id, filename, mime, data)
    return document_view(document)


@router.get("/documents/{doc_id}/file")
async def document_pdf(doc_id: str, user: CurrentUser, c: AppContainer) -> Response:
    _, data = await c.documents.read_pdf(doc_id, user.id)
    headers = {"Cache-Control": "private, max-age=3600"}
    return Response(data, media_type="application/pdf", headers=headers)


@router.get("/documents/{doc_id}/download")
async def document_original(doc_id: str, user: CurrentUser, c: AppContainer) -> Response:
    document, data = await c.documents.read_original(doc_id, user.id)
    encoded_name = quote(document.name)
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"}
    return Response(data, media_type=document.mime, headers=headers)


@router.patch("/documents/{doc_id}")
async def patch_document(doc_id: str, body: DocumentPatch, user: CurrentUser, c: AppContainer) -> dict:
    document = await c.documents.set_allow_download(doc_id, user.id, body.allow_download)
    return document_view(document)


@router.delete("/documents/{doc_id}", status_code=204)
async def delete_document(doc_id: str, user: CurrentUser, c: AppContainer) -> Response:
    await c.documents.delete_document(doc_id, user.id)
    return Response(status_code=204)
