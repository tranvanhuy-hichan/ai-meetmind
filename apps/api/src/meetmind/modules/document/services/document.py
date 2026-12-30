from __future__ import annotations

import uuid
from pathlib import PurePath

from meetmind.common.errors import Invalid, NotFound, PermissionDenied
from meetmind.common.ports import EventBus, ObjectStore
from meetmind.common.topics import meeting_topic
from meetmind.modules.document.models.document import Document
from meetmind.modules.document.ports.document import DocumentProcessor
from meetmind.modules.document.repositories.document import DocumentRepository
from meetmind.modules.document.schemas.document import document_view
from meetmind.modules.meeting.services.access import AccessService

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".odt", ".odp"}
ONE_MEGABYTE = 1024 * 1024
DEFAULT_MAX_BYTES = 50 * ONE_MEGABYTE


class DocumentService:
    def __init__(
        self,
        document_repository: DocumentRepository,
        store: ObjectStore,
        processor: DocumentProcessor,
        access: AccessService,
        bus: EventBus,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ):
        self._document_repository = document_repository
        self._store = store
        self._processor = processor
        self._access = access
        self._bus = bus
        self._max_bytes = max_bytes

    async def upload(self, meeting_id: str, user_id: str, filename: str, mime: str, data: bytes) -> Document:
        await self._access.require_manager(meeting_id, user_id)
        meeting = await self._access.get_meeting(meeting_id)

        name = PurePath(filename or "").name
        extension = PurePath(name).suffix.lower()
        self._check_file(extension, data)

        processed = await self._processor.process(name, data)

        document_id = uuid.uuid4().hex[:12]
        folder = f"orgs/{meeting.org_id}/meetings/{meeting_id}/documents/{document_id}"
        original_key = f"{folder}/original{extension}"
        pdf_key = f"{folder}/document.pdf"
        await self._store.put(original_key, data)
        await self._store.put(pdf_key, processed.pdf)

        existing_documents = await self._document_repository.list_documents(meeting_id)
        new_document = Document(
            id=document_id,
            meeting_id=meeting_id,
            uploader_id=user_id,
            name=name,
            mime=mime or "application/octet-stream",
            size=len(data),
            original_key=original_key,
            pdf_key=pdf_key,
            page_count=processed.page_count,
            order_idx=len(existing_documents),
        )
        saved_document = await self._document_repository.add_document(new_document)

        event = {"type": "doc.added", "document": document_view(saved_document)}
        await self._notify_room(meeting_id, event)

        return saved_document

    async def list_documents(self, meeting_id: str, user_id: str) -> list[Document]:
        await self._access.require_member(meeting_id, user_id)

        documents = await self._document_repository.list_documents(meeting_id)
        return documents

    async def read_pdf(self, document_id: str, user_id: str) -> tuple[Document, bytes]:
        document = await self._find_document(document_id)
        await self._access.require_member(document.meeting_id, user_id)

        pdf_bytes = await self._store.get(document.pdf_key)
        return document, pdf_bytes

    async def read_original(self, document_id: str, user_id: str) -> tuple[Document, bytes]:
        document = await self._find_document(document_id)
        actor = await self._access.require_member(document.meeting_id, user_id)

        if not actor.can_manage and not document.allow_download:
            raise PermissionDenied("Chủ trì chưa cho phép tải tài liệu này")

        original_bytes = await self._store.get(document.original_key)
        return document, original_bytes

    async def set_allow_download(self, document_id: str, user_id: str, allow: bool) -> Document:
        document = await self._find_document(document_id)
        await self._access.require_manager(document.meeting_id, user_id)

        await self._document_repository.set_allow_download(document_id, allow)
        document.allow_download = allow
        event = {"type": "doc.updated", "document": document_view(document)}
        await self._notify_room(document.meeting_id, event)

        return document

    async def delete_document(self, document_id: str, user_id: str) -> None:
        document = await self._find_document(document_id)
        await self._access.require_manager(document.meeting_id, user_id)

        await self._document_repository.delete_document(document_id)
        await self._store.delete(document.original_key)
        await self._store.delete(document.pdf_key)
        event = {"type": "doc.removed", "doc_id": document_id}
        await self._notify_room(document.meeting_id, event)

    def _check_file(self, extension: str, data: bytes) -> None:
        if extension not in ALLOWED_EXTENSIONS:
            raise Invalid("Chỉ hỗ trợ PDF, Word (.docx, .doc, .odt) và PowerPoint (.pptx, .ppt, .odp)")
        if len(data) == 0:
            raise Invalid("Tệp rỗng")
        if len(data) > self._max_bytes:
            max_megabytes = self._max_bytes // ONE_MEGABYTE
            raise Invalid(f"Tệp vượt quá {max_megabytes} MB")

    async def _find_document(self, document_id: str) -> Document:
        document = await self._document_repository.get_document(document_id)
        if document is None:
            raise NotFound("Không tìm thấy tài liệu")
        return document

    async def _notify_room(self, meeting_id: str, event: dict) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, event)
