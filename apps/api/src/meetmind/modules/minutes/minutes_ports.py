from __future__ import annotations

from typing import Protocol

from meetmind.modules.meeting.meeting_model import Meeting, Participant
from meetmind.modules.minutes.minutes_model import Minutes


class MinutesExporter(Protocol):
    content_type: str
    extension: str

    def export(self, meeting: Meeting, minutes: Minutes, participants: list[Participant]) -> bytes: ...
