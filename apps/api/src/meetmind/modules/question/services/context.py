from __future__ import annotations

import asyncio
import logging
from typing import Callable

from meetmind.common.dates import format_local
from meetmind.common.ports import ObjectStore
from meetmind.modules.chat.repositories.chat import ChatRepository
from meetmind.modules.document.models.document import Document
from meetmind.modules.document.repositories.document import DocumentRepository
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.poll.repositories.poll import PollRepository

log = logging.getLogger(__name__)

MAX_CHAT_MESSAGES = 500


class MeetingContext:
    # Everything about a meeting, besides what was said, that a question may be about.

    def __init__(
        self,
        meeting_repository: MeetingRepository,
        document_repository: DocumentRepository,
        chat_repository: ChatRepository,
        poll_repository: PollRepository,
        store: ObjectStore,
        read_pdf_text: Callable[[bytes], str],
        max_chars: int,
    ):
        self._meeting_repository = meeting_repository
        self._document_repository = document_repository
        self._chat_repository = chat_repository
        self._poll_repository = poll_repository
        self._store = store
        self._read_pdf_text = read_pdf_text
        self._max_chars = max_chars
        self._text_by_document: dict[str, str] = {}    # an uploaded file never changes

    async def load(self, meeting_id: str) -> dict[str, str]:
        sections = {
            "about": await self._describe_meeting(meeting_id),
            "members": await self._describe_members(meeting_id),
            "documents": await self._describe_documents(meeting_id),
            "chat": await self._describe_chat(meeting_id),
            "polls": await self._describe_polls(meeting_id),
        }
        for name, text in sections.items():
            sections[name] = text[: self._max_chars] or "-"
        return sections

    async def member_names(self, meeting_id: str) -> list[str]:
        participants = await self._meeting_repository.list_participants(meeting_id)
        return [participant.name for participant in participants]

    async def _describe_meeting(self, meeting_id: str) -> str:
        meeting = await self._meeting_repository.get_meeting(meeting_id)
        lines = [f"Title: {meeting.title}"]
        if meeting.started_at is not None:
            lines.append(f"Started: {format_local(meeting.started_at)}")
        if meeting.ended_at is not None:
            lines.append(f"Ended: {format_local(meeting.ended_at)}")
        return "\n".join(lines)

    async def _describe_members(self, meeting_id: str) -> str:
        participants = await self._meeting_repository.list_participants(meeting_id)
        lines = [f"{participant.name} ({participant.role})" for participant in participants]
        return "\n".join(lines)

    async def _describe_documents(self, meeting_id: str) -> str:
        documents = await self._document_repository.list_documents(meeting_id)
        parts = []
        for document in documents:
            text = await self._load_document_text(document)
            parts.append(f"### {document.name} ({document.page_count} trang)\n{text}")
        return "\n\n".join(parts)

    async def _load_document_text(self, document: Document) -> str:
        if document.id in self._text_by_document:
            return self._text_by_document[document.id]
        try:
            pdf = await self._store.get(document.pdf_key)
            text = await asyncio.to_thread(self._read_pdf_text, pdf)
        except Exception:
            log.exception("cannot read the text of document %s", document.id)
            return "(không đọc được nội dung)"
        self._text_by_document[document.id] = text
        return text

    async def _describe_chat(self, meeting_id: str) -> str:
        messages = await self._chat_repository.latest(meeting_id, MAX_CHAT_MESSAGES)
        lines = [f"{message.name}: {message.text}" for message in messages]
        return "\n".join(lines)

    async def _describe_polls(self, meeting_id: str) -> str:
        polls = await self._poll_repository.list_for(meeting_id)
        lines = []
        for poll in polls:
            results = [f"{option}: {count} phiếu" for option, count in zip(poll.options, poll.votes)]
            state = "còn mở" if poll.closed_at is None else "đã đóng"
            lines.append(f"{poll.question} ({state}, {poll.voter_count} người bỏ phiếu) | " + "; ".join(results))
        return "\n".join(lines)
