from __future__ import annotations

from meetmind.common.ports import EventBus
from meetmind.modules.meeting.services.access import AccessService
from meetmind.common.topics import meeting_topic
from meetmind.common.checks import require_text
from meetmind.common.errors import Invalid, NotFound
from meetmind.modules.poll.schemas.poll import poll_view
from meetmind.modules.poll.models.poll import Poll
from meetmind.modules.poll.repositories.poll import PollRepository

MIN_OPTIONS = 2
MAX_OPTIONS = 8
MAX_QUESTION = 300
MAX_OPTION = 120


class PollService:
    def __init__(self, repository: PollRepository, access: AccessService, bus: EventBus):
        self._repository = repository
        self._access = access
        self._bus = bus

    async def list_for(self, meeting_id: str, user_id: str) -> list[dict]:
        await self._access.require_member(meeting_id, user_id)
        choices_by_poll = await self._repository.choices(meeting_id, user_id)
        polls = await self._repository.list_for(meeting_id)

        views = []
        for poll in polls:
            my_choices = choices_by_poll.get(poll.id, [])
            views.append(_view_with_choices(poll, my_choices))
        return views

    async def create(self, meeting_id: str, user_id: str, question: str, options: list[str], is_multiple: bool) -> dict:
        await self._access.require_manager(meeting_id, user_id)
        await self._access.get_open_meeting(meeting_id)
        question = require_text(question, MAX_QUESTION, "Câu hỏi")
        cleaned_options = _clean_options(options)
        poll = await self._repository.add(meeting_id, question, cleaned_options, is_multiple)
        await self._announce(poll)
        return _view_with_choices(poll, [])

    async def vote(self, meeting_id: str, poll_id: str, user_id: str, choices: list[int]) -> dict:
        await self._access.require_member(meeting_id, user_id)
        await self._access.get_open_meeting(meeting_id)
        poll = await self._find_poll(meeting_id, poll_id)
        choices = sorted(set(choices))
        _check_choices(poll, choices)

        counted = await self._repository.vote(poll_id, user_id, choices)
        if counted is None:
            raise Invalid("Phiếu đã đóng")
        await self._announce(counted)
        return _view_with_choices(counted, choices)

    async def close(self, meeting_id: str, poll_id: str, user_id: str) -> None:
        await self._access.require_manager(meeting_id, user_id)
        await self._find_poll(meeting_id, poll_id)
        closed = await self._repository.close(poll_id)
        if closed is not None:    # None: somebody closed it a moment ago
            await self._announce(closed)

    async def _announce(self, poll: Poll) -> None:
        topic = meeting_topic(poll.meeting_id)
        event = {"type": "poll.changed", "poll": poll_view(poll)}
        await self._bus.publish(topic, event)

    async def _find_poll(self, meeting_id: str, poll_id: str) -> Poll:
        poll = await self._repository.get(poll_id)
        if poll is None or poll.meeting_id != meeting_id:
            raise NotFound("Không tìm thấy phiếu")
        return poll


def _view_with_choices(poll: Poll, my_choices: list[int]) -> dict:
    view = poll_view(poll)
    view["my_choices"] = my_choices
    return view


def _clean_options(options: list[str]) -> list[str]:
    cleaned_options = []
    for option in options:
        option = option.strip()
        if option:
            cleaned_options.append(option)

    distinct_options = {option.casefold() for option in cleaned_options}
    if len(distinct_options) != len(cleaned_options):
        raise Invalid("Các phương án phải khác nhau")
    if len(cleaned_options) < MIN_OPTIONS or len(cleaned_options) > MAX_OPTIONS:
        raise Invalid(f"Phiếu cần từ {MIN_OPTIONS} đến {MAX_OPTIONS} phương án")
    for option in cleaned_options:
        if len(option) > MAX_OPTION:
            raise Invalid(f"Mỗi phương án dài tối đa {MAX_OPTION} ký tự")
    return cleaned_options


def _check_choices(poll: Poll, choices: list[int]) -> None:
    if not choices or choices[0] < 0 or choices[-1] >= len(poll.options):
        raise Invalid("Hãy chọn một phương án có trong phiếu")
    if len(choices) > 1 and not poll.is_multiple:
        raise Invalid("Phiếu này chỉ được chọn một phương án")
