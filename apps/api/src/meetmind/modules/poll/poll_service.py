from __future__ import annotations

from meetmind.application.ports import EventBus
from meetmind.application.services.access import AccessService
from meetmind.application.services.topics import meeting_topic
from meetmind.common.checks import require_found, require_text
from meetmind.domain.errors import Invalid
from meetmind.modules.poll.poll_mapper import poll_view
from meetmind.modules.poll.poll_model import Poll
from meetmind.modules.poll.poll_ports import PollRepository

MIN_OPTIONS = 2
MAX_OPTIONS = 8
MAX_QUESTION = 300
MAX_OPTION = 120


class PollService:
    """Hosts ask, everybody in the meeting votes, and everybody sees the totals change."""

    def __init__(self, repository: PollRepository, access: AccessService, bus: EventBus):
        self._repository = repository
        self._access = access
        self._bus = bus

    async def list_for(self, meeting_id: str, user_id: str) -> list[dict]:
        await self._access.member(meeting_id, user_id)
        chosen = await self._repository.choices(meeting_id, user_id)
        return [{**poll_view(poll), "my_choices": chosen.get(poll.id, [])} for poll in await self._repository.list_for(meeting_id)]

    async def create(self, meeting_id: str, user_id: str, question: str, options: list[str], is_multiple: bool) -> dict:
        await self._access.manager(meeting_id, user_id)
        await self._access.open_meeting(meeting_id)
        question = require_text(question, MAX_QUESTION, "Câu hỏi")
        poll = await self._repository.add(meeting_id, question, _clean_options(options), is_multiple)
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
        counted = await self._repository.vote(poll_id, user_id, choices)
        if counted is None:
            raise Invalid("Phiếu đã đóng")
        await self._announce(counted)
        return {**poll_view(counted), "my_choices": choices}

    async def close(self, meeting_id: str, poll_id: str, user_id: str) -> None:
        await self._access.manager(meeting_id, user_id)
        await self._poll(meeting_id, poll_id)
        closed = await self._repository.close(poll_id)
        if closed is not None:  # None: somebody closed it a moment ago
            await self._announce(closed)

    async def _poll(self, meeting_id: str, poll_id: str) -> Poll:
        poll = await self._repository.get(poll_id)
        if poll is not None and poll.meeting_id != meeting_id:
            poll = None  # a poll of another meeting does not exist here
        return require_found(poll, "Không tìm thấy phiếu")

    async def _announce(self, poll: Poll) -> None:
        await self._bus.publish(meeting_topic(poll.meeting_id), {"type": "poll.changed", "poll": poll_view(poll)})


def _clean_options(options: list[str]) -> list[str]:
    cleaned = [option.strip() for option in options if option.strip()]
    if len({option.casefold() for option in cleaned}) != len(cleaned):
        raise Invalid("Các phương án phải khác nhau")
    if not MIN_OPTIONS <= len(cleaned) <= MAX_OPTIONS:
        raise Invalid(f"Phiếu cần từ {MIN_OPTIONS} đến {MAX_OPTIONS} phương án")
    if any(len(option) > MAX_OPTION for option in cleaned):
        raise Invalid(f"Mỗi phương án dài tối đa {MAX_OPTION} ký tự")
    return cleaned
