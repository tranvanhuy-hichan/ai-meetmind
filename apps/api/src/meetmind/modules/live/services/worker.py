"""Workers announce themselves again and again; one that stops doing so is forgotten."""
from __future__ import annotations

import asyncio
import logging

from meetmind.modules.live.ports.live import WorkerRegistry
from meetmind.modules.live.models.worker import Worker, WorkerKind

log = logging.getLogger(__name__)

ANNOUNCE_EVERY_S = 10


class WorkerAnnouncer:
    """Runs in an API process on a worker machine, so the gateway of the main machine finds it."""

    def __init__(self, registry: WorkerRegistry, me: Worker, every_s: float = ANNOUNCE_EVERY_S):
        self._registry = registry
        self._me = me
        self._every = every_s

    async def run(self) -> None:
        while True:
            try:
                await self._registry.announce(WorkerKind.API, self._me)
            except Exception:
                log.warning("could not announce this API process, trying again")
            await asyncio.sleep(self._every)

    async def stop(self) -> None:
        try:
            await self._registry.withdraw(WorkerKind.API, self._me)
        except Exception:
            log.warning("could not withdraw this API process, it is forgotten by itself")
