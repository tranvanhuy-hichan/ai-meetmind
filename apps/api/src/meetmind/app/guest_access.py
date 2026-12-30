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


async def is_open_to_guest(container: Container, meeting_id: str, method: str, path: str) -> bool:
    if _matches(_ALWAYS, method, path, meeting_id):
        return True
    if not _matches(_WHILE_OPEN, method, path, meeting_id):
        return False
    return await is_meeting_open(container, meeting_id)


async def is_meeting_open(container: Container, meeting_id: str) -> bool:
    meeting = await container.meeting_repository.get_meeting(meeting_id)
    if meeting is None:
        return False
    status = MeetingStatus(meeting.status)
    return not status.is_over


def _matches(rules: tuple[tuple[str, str], ...], method: str, path: str, meeting_id: str) -> bool:
    escaped_meeting_id = re.escape(meeting_id)
    for allowed_method, template in rules:
        pattern = template.replace("{meeting}", escaped_meeting_id)
        pattern = pattern.replace("{id}", "[A-Za-z0-9_-]+")
        if method == allowed_method and re.fullmatch(pattern, path):
            return True
    return False
