from __future__ import annotations

from meetmind.application.ports import EventBus, PollStore
from meetmind.application.services.access import AccessService
from meetmind.application.services.timestamps import utc_iso
from meetmind.application.services.topics import meeting_topic
from meetmind.domain.errors import Invalid, NotFound
from meetmind.domain.models import Poll

MIN_OPTIONS = 2
MAX_OPTIONS = 8
MAX_QUESTION = 300
MAX_OPTION = 120


class PollService:
    """Hosts ask, everybody in the meeting votes, and everybody sees the totals change."""

    def __init__(self, store: PollStore, access: AccessService, bus: EventBus):
        self._store = store
        self._access = access
        self._bus = bus

    async def list_for(self, meeting_id: str, user_id: str) -> list[dict]:
        await self._access.member(meeting_id, user_id)
        chosen = await self._store.choices(meeting_id, user_id)
        return [{**poll_view(poll), "my_choices": chosen.get(poll.id, [])} for poll in await self._store.list_for(meeting_id)]

    async def create(self, meeting_id: str, user_id: str, question: str, options: list[str], is_multiple: bool) -> dict:
        await self._access.manager(meeting_id, user_id)
        await self._access.open_meeting(meeting_id)
        question = _clean_question(question)
        poll = await self._store.add(meeting_id, question, _clean_options(options), is_multiple)
        await self._announce(poll)
        return {**poll_view(poll), "my_choices": []}

    async def vote(self, meeting_id: str, poll_id: str, user_id: str, choices: list[int]) -> dict:
        """Voting again replaces the earlier vote."""
        await self._access.member(meeting_id, user_id)
        await self._access.open_meeting(meeting_id)
        poll = await self._poll(meeting_id, poll_id)
        choices = sorted(set(choices))
        if not choices or choices[0] < 0 or choices[-1] >= len(poll.options):
            raise Invalid("Hãy chọn một phương án có trong phiếu")
        if len(choices) > 1 and not poll.is_multiple:
            raise Invalid("Phiếu này chỉ được chọn một phương án")
        counted = await self._store.vote(poll_id, user_id, choices)
        if counted is None:
            raise Invalid("Phiếu đã đóng")
        await self._announce(counted)
        return {**poll_view(counted), "my_choices": choices}

    async def close(self, meeting_id: str, poll_id: str, user_id: str) -> None:
        await self._access.manager(meeting_id, user_id)
        await self._poll(meeting_id, poll_id)
        closed = await self._store.close(poll_id)
        if closed is not None:  # None: somebody closed it a moment ago
            await self._announce(closed)

    async def _poll(self, meeting_id: str, poll_id: str) -> Poll:
        poll = await self._store.get(poll_id)
        if poll is None or poll.meeting_id != meeting_id:
            raise NotFound("Không tìm thấy phiếu")
        return poll

    async def _announce(self, poll: Poll) -> None:
        await self._bus.publish(meeting_topic(poll.meeting_id), {"type": "poll.changed", "poll": poll_view(poll)})


def _clean_question(question: str) -> str:
    question = question.strip()
    if not question:
        raise Invalid("Hãy nhập câu hỏi")
    if len(question) > MAX_QUESTION:
        raise Invalid(f"Câu hỏi dài tối đa {MAX_QUESTION} ký tự")
    return question


def _clean_options(options: list[str]) -> list[str]:
    cleaned = [option.strip() for option in options if option.strip()]
    if len({option.casefold() for option in cleaned}) != len(cleaned):
        raise Invalid("Các phương án phải khác nhau")
    if not MIN_OPTIONS <= len(cleaned) <= MAX_OPTIONS:
        raise Invalid(f"Phiếu cần từ {MIN_OPTIONS} đến {MAX_OPTIONS} phương án")
    if any(len(option) > MAX_OPTION for option in cleaned):
        raise Invalid(f"Mỗi phương án dài tối đa {MAX_OPTION} ký tự")
    return cleaned


def poll_view(poll: Poll) -> dict:
    return {
        "id": poll.id,
        "question": poll.question,
        "options": [{"text": text, "votes": votes} for text, votes in zip(poll.options, poll.votes)],
        "is_multiple": poll.is_multiple,
        "is_open": poll.closed_at is None,
        "voter_count": poll.voter_count,
        "revision": poll.revision,
        "created_at": utc_iso(poll.created_at),
    }
