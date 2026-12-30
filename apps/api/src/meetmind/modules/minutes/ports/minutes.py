from __future__ import annotations

from typing import Protocol

from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.minutes.models.minutes import Minutes


class MinutesExporter(Protocol):
    content_type: str
    extension: str

    def export(self, meeting: Meeting, minutes: Minutes, participants: list[Participant]) -> bytes: ...
