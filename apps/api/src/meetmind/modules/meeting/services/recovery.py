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
        await self._release_orphaned_bots()
        while True:
            try:
                closed_ids = await self.close_abandoned_meetings()
                if closed_ids:
                    await self._release_orphaned_bots()
            except Exception:
                log.exception("could not look for abandoned meetings")
            await asyncio.sleep(CHECK_EVERY_S)

    async def close_abandoned_meetings(self) -> list[str]:
        closed_ids = await self._close_all_abandoned()
        for meeting_id in closed_ids:
            log.info("closed meeting %s, its API process is gone", meeting_id)
            try:
                await self._finalize(meeting_id)
            except Exception:
                log.exception("could not finalize recovered meeting %s", meeting_id)
        return closed_ids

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

    async def _close_all_abandoned(self) -> list[str]:
        closed_ids = []
        meetings = await self._meeting_repository.list_meetings_by_status(_RUNNING)
        for meeting in meetings:
            is_closed = await self._close(meeting.id)
            if is_closed:
                closed_ids.append(meeting.id)
        return closed_ids

    async def _close(self, meeting_id: str) -> bool:
        is_acquired = await self._leases.acquire(meeting_id)
        if not is_acquired:
            return False        # somebody is looking after it, or is closing it right now
        try:
            current = await self._meeting_repository.get_meeting(meeting_id)
            if current is None or current.status not in _RUNNING:
                return False    # it ended normally between the listing and the lease
            now = datetime.now(timezone.utc)
            await self._meeting_repository.end_meeting(meeting_id, now)
            return True
        finally:
            await self._leases.release(meeting_id)
