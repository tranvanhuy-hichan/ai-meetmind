from __future__ import annotations

from typing import Protocol

from meetmind.modules.poll.poll_model import Poll


class PollRepository(Protocol):
    async def add(self, meeting_id: str, question: str, options: list[str], is_multiple: bool) -> Poll: ...

    async def get(self, poll_id: str) -> Poll | None: ...

    async def list_for(self, meeting_id: str) -> list[Poll]:
        """Newest first."""
        ...

    async def choices(self, meeting_id: str, user_id: str) -> dict[str, list[int]]:
        """What one person chose, by poll id."""
        ...

    async def vote(self, poll_id: str, user_id: str, choices: list[int]) -> Poll | None:
        """Replaces this person's vote. None when the poll is closed."""
        ...

    async def close(self, poll_id: str) -> Poll | None:
        """None when it was closed already."""
        ...
