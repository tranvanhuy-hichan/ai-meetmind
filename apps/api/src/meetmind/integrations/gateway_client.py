"""Keeps the list of API workers that nginx includes in its upstream. nginx reloads itself when the file changes
(infra/nginx/watch-workers.sh)."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import httpx

from meetmind.modules.live.ports.live import WorkerRegistry
from meetmind.modules.live.models.worker import Worker, WorkerKind

log = logging.getLogger(__name__)

_CHECK_EVERY_S = 3
_CHECK_TIMEOUT_S = 2
_FAILURES_ALLOWED = 2  # one slow answer of a busy worker is no reason to take it out


class GatewayWorkers:
    def __init__(self, registry: WorkerRegistry, path: Path, http: httpx.AsyncClient | None = None):
        self._registry = registry
        self._path = path
        self._http = http or httpx.AsyncClient(timeout=_CHECK_TIMEOUT_S)
        self._listed: dict[Worker, int] = {}  # worker -> failed checks in a row
        self._refused: set[Worker] = set()  # so a problem is logged once, not every few seconds

    async def run(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception:
                log.exception("could not refresh the API workers of the gateway, keeping the last list")
            await asyncio.sleep(_CHECK_EVERY_S)

    async def refresh(self) -> None:
        announced = await self._registry.alive(WorkerKind.API)
        answers = await asyncio.gather(*(self._answers(worker) for worker in announced))
        listed: dict[Worker, int] = {}
        for worker, is_answering in zip(announced, answers):
            if is_answering:
                listed[worker] = 0
            elif self._listed.get(worker, _FAILURES_ALLOWED) + 1 <= _FAILURES_ALLOWED:
                listed[worker] = self._listed[worker] + 1
        self._report_refused({worker for worker in announced if worker not in listed})
        self._listed = listed
        self._write(render_servers(list(listed)))

    async def _answers(self, worker: Worker) -> bool:
        """Announced is not enough: a firewall may be in between, or something else may answer on that port."""
        try:
            body = (await self._http.get(f"http://{worker.address}/api/health")).raise_for_status().json()
            return body["node"] == worker.name and body["shared_state"] is True
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return False

    def _report_refused(self, refused: set[Worker]) -> None:
        for worker in refused - self._refused:
            log.warning("API worker %s does not answer at %s; check its firewall", worker.name, worker.address)
        self._refused = refused

    def _write(self, text: str) -> None:
        if self._path.exists() and self._path.read_text() == text:
            return
        draft = self._path.with_suffix(".tmp")
        draft.write_text(text)
        draft.replace(self._path)  # nginx never sees half a file
        log.warning("gateway: %d API worker(s) besides this machine", len(self._listed))


def render_servers(workers: list[Worker]) -> str:
    lines = [f"server {worker.address} max_fails=1 fail_timeout=5s;" for worker in workers]
    return "".join(f"{line}\n" for line in sorted(lines))
