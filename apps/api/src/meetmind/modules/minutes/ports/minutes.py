from __future__ import annotations

from datetime import datetime
from typing import Protocol

from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.minutes.models.minutes import Minutes, MinutesRecord


class MinutesExporter(Protocol):
    content_type: str
    extension: str

    def export(self, meeting: Meeting, minutes: Minutes, participants: list[Participant]) -> bytes: ...


class MinutesRepository(Protocol):
    # minutes
    async def get_minutes(self, meeting_id: str) -> MinutesRecord | None: ...
    async def save_minutes(self, meeting_id: str, minutes: Minutes, status: str, updated_at: datetime | None = None) -> MinutesRecord: ...
    async def list_untracked_minutes(self) -> list[MinutesRecord]:
        """Minutes from before tasks and search existed: they have to be saved once more."""
        ...
