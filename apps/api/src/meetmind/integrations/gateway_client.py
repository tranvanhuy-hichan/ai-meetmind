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
_FAILURES_ALLOWED = 2    # one slow answer of a busy worker is no reason to take it out


class GatewayWorkers:
    def __init__(self, registry: WorkerRegistry, path: Path, http: httpx.AsyncClient | None = None):
        self._registry = registry
        self._path = path
        if http is None:
            http = httpx.AsyncClient(timeout=_CHECK_TIMEOUT_S)
        self._http = http
        self._listed: dict[Worker, int] = {}    # worker -> failed checks in a row
        self._refused: set[Worker] = set()      # so a problem is logged once, not every few seconds

    async def run(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception:
                log.exception("could not refresh the API workers of the gateway, keeping the last list")
            await asyncio.sleep(_CHECK_EVERY_S)

    async def refresh(self) -> None:
        announced = await self._registry.alive(WorkerKind.API)
        checks = [self._answers(worker) for worker in announced]
        answers = await asyncio.gather(*checks)
        listed = self._count_failures(announced, answers)

        refused = {worker for worker in announced if worker not in listed}
        self._report_refused(refused)
        self._listed = listed

        servers = render_servers(list(listed))
        self._write(servers)

    def _count_failures(self, announced: list[Worker], answers: list[bool]) -> dict[Worker, int]:
        listed: dict[Worker, int] = {}
        for worker, is_answering in zip(announced, answers):
            if is_answering:
                listed[worker] = 0
                continue
            # A worker that was not listed before has to answer once before it gets in.
            failures = self._listed.get(worker, _FAILURES_ALLOWED) + 1
            if failures <= _FAILURES_ALLOWED:
                listed[worker] = failures
        return listed

    async def _answers(self, worker: Worker) -> bool:
        try:
            response = await self._http.get(f"http://{worker.address}/api/health")
            response.raise_for_status()
            body = response.json()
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
        draft.replace(self._path)    # nginx never sees half a file
        log.warning("gateway: %d API worker(s) besides this machine", len(self._listed))


def render_servers(workers: list[Worker]) -> str:
    lines = [f"server {worker.address} max_fails=1 fail_timeout=5s;" for worker in workers]
    text = ""
    for line in sorted(lines):
        text += f"{line}\n"
    return text
