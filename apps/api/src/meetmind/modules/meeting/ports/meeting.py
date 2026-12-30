from __future__ import annotations

from typing import Protocol


class MeetingLeases(Protocol):
    async def acquire(self, meeting_id: str) -> bool: ...

    async def renew(self, meeting_id: str) -> bool:
        ...

    async def release(self, meeting_id: str) -> None: ...

    async def is_held(self, meeting_id: str) -> bool:
        ...
