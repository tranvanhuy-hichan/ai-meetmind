from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Awaitable, Callable

from meetmind.modules.meeting.models.meeting import MeetingStatus
from meetmind.modules.meeting.ports.meeting import MeetingLeases
from meetmind.modules.meeting.repositories.meeting import MeetingRepository

log = logging.getLogger(__name__)

CHECK_EVERY_S = 30
_RUNNING = [MeetingStatus.BOT_JOINING.value, MeetingStatus.LIVE.value]

IsActive = Callable[[str], Awaitable[bool]]


class RecoveryService:
    """Closes meetings whose API process is gone.

    A meeting that looks live but that nobody holds a lease for has lost the process that listened to its bot. It is
    closed as ended and goes through the normal after-meeting step, so whatever was transcribed still becomes
    minutes. Bots left behind in rooms are told to leave."""

    def __init__(
        self,
        meeting_repository: MeetingRepository,
        leases: MeetingLeases,
        finalize: Callable[[str], Awaitable[None]],
        release_bots: Callable[[IsActive], Awaitable[int]] | None = None,
    ):
        self._meeting_repository = meeting_repository
        self._leases = leases
        self._finalize = finalize
        self._release_bots = release_bots

    async def run(self) -> None:
        """Checks once at start-up and then regularly, because another process can die at any time."""
        await self._release_orphaned_bots()
        while True:
            try:
                if await self.close_abandoned_meetings():
                    await self._release_orphaned_bots()
            except Exception:
                log.exception("could not look for abandoned meetings")
            await asyncio.sleep(CHECK_EVERY_S)

    async def close_abandoned_meetings(self) -> list[str]:
        """Returns the ids of the meetings this process closed."""
        closed = []
        for meeting in await self._meeting_repository.list_meetings_by_status(_RUNNING):
            if await self._close(meeting.id):
                closed.append(meeting.id)
        for meeting_id in closed:
            log.info("closed meeting %s, its API process is gone", meeting_id)
            try:
                await self._finalize(meeting_id)
            except Exception:
                log.exception("could not finalize recovered meeting %s", meeting_id)
        return closed

    async def _close(self, meeting_id: str) -> bool:
        if not await self._leases.acquire(meeting_id):
            return False  # somebody is looking after it, or is closing it right now
        try:
            current = await self._meeting_repository.get_meeting(meeting_id)
            if current is None or current.status not in _RUNNING:
                return False  # it ended normally between the listing and the lease
            await self._meeting_repository.update_meeting(
                meeting_id, status=MeetingStatus.ENDED.value, ended_at=datetime.now(timezone.utc)
            )
            return True
        finally:
            await self._leases.release(meeting_id)

    async def _release_orphaned_bots(self) -> None:
        if self._release_bots is None:
            return
        try:
            released = await self._release_bots(self._leases.is_held)
        except Exception:
            log.exception("could not release orphaned bots")
            return
        if released:
            log.info("made %d orphaned bot(s) leave their meetings", released)
