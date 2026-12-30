from __future__ import annotations

from typing import Protocol


class MeetingLeases(Protocol):
    """Which API process is listening to the bot of a meeting. A lease expires unless its owner renews it."""

    async def acquire(self, meeting_id: str) -> bool: ...

    async def renew(self, meeting_id: str) -> bool:
        """False when another process owns the meeting now."""
        ...

    async def release(self, meeting_id: str) -> None: ...

    async def is_held(self, meeting_id: str) -> bool:
        """True when any process, this one included, owns the meeting."""
        ...
