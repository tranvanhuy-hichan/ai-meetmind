"""What a guest token opens. Everything that is not listed here is closed to guests."""
from __future__ import annotations

import re

from meetmind.app.container import Container
from meetmind.modules.meeting.models.meeting import MeetingStatus

# readable after the meeting too, so the page can say that it is over
_ALWAYS = (("GET", "/api/me"), ("GET", "/api/meetings/{meeting}"))
_WHILE_OPEN = (
    ("PUT", "/api/meetings/{meeting}/me"),
    ("POST", "/api/meetings/{meeting}/video-token"),
    ("GET", "/api/meetings/{meeting}/messages"),
    ("POST", "/api/meetings/{meeting}/messages"),
    ("GET", "/api/meetings/{meeting}/polls"),
    ("PUT", "/api/meetings/{meeting}/polls/{id}/vote"),
    ("GET", "/api/meetings/{meeting}/transcript"),
    ("POST", "/api/meetings/{meeting}/transcript/translate"),
    # the service checks that the document belongs to a meeting of the reader, and a guest has only one
    ("GET", "/api/documents/{id}/file"),
)


def _matches(rules: tuple[tuple[str, str], ...], method: str, path: str, meeting_id: str) -> bool:
    for allowed_method, template in rules:
        pattern = template.replace("{meeting}", re.escape(meeting_id)).replace("{id}", "[A-Za-z0-9_-]+")
        if method == allowed_method and re.fullmatch(pattern, path):
            return True
    return False


async def is_open_to_guest(container: Container, meeting_id: str, method: str, path: str) -> bool:
    if _matches(_ALWAYS, method, path, meeting_id):
        return True
    if not _matches(_WHILE_OPEN, method, path, meeting_id):
        return False
    return await is_meeting_open(container, meeting_id)


async def is_meeting_open(container: Container, meeting_id: str) -> bool:
    meeting = await container.meeting_repository.get_meeting(meeting_id)
    return meeting is not None and not MeetingStatus(meeting.status).is_over
