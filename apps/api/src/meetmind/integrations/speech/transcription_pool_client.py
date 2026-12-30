"""Chooses which machine transcribes a meeting: the least busy worker, or this machine when there is none."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from meetmind.modules.live.ports.live import WorkerRegistry
from meetmind.modules.live.models.worker import Worker, WorkerKind

log = logging.getLogger(__name__)

_HEALTH_TIMEOUT_S = 2
_NOT_READY = "Dịch vụ phiên âm chưa sẵn sàng. Chạy make whisper-start hoặc make whisper-local trước."


@dataclass(frozen=True)
class TranscriptionServer:
    name: str
    url: str  # as this process reaches it
    audio_url: str  # as Attendee reaches it, which may be from inside a container


@dataclass(frozen=True)
class TranscriptionSession:
    server: TranscriptionServer
    id: str
    token: str
    http: httpx.AsyncClient

    @property
    def path(self) -> str:
        return f"/v1/realtime/sessions/{self.id}"

    def socket_url(self, base: str) -> str:
        return f"{base}/v1/realtime/audio/{self.id}?token={quote(self.token, safe='')}"


class TranscriptionPool:
    def __init__(
        self,
        local: TranscriptionServer,
        api_key: str,
        workers: WorkerRegistry | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._local = local
        self._key = api_key
        self._workers = workers
        self._transport = transport
        self._clients: dict[str, httpx.AsyncClient] = {}

    async def open(self, language: str | None = None) -> TranscriptionSession:
        """A session stays on the machine that opened it until the meeting is over."""
        if not self._key:
            raise RuntimeError("Thiếu WHISPER_API_KEY. Chạy make whisper-setup và khởi động lại backend.")
        for server in [*await self._free_workers(), self._local]:
            http = self._client(server)
            try:
                response = await http.post("/v1/realtime/sessions", json={"language": language})
                response.raise_for_status()
            except httpx.HTTPError:
                log.warning("transcription on %s is not available", server.name)
                continue
            body = response.json()
            log.warning("transcription runs on %s", server.name)
            return TranscriptionSession(server, body["id"], body["token"], http)
        raise RuntimeError(_NOT_READY)

    async def require_local(self) -> None:
        if await self._load(self._local) is None:
            raise RuntimeError(_NOT_READY)

    async def is_reachable(self, worker: Worker) -> bool:
        return await self._load(_as_server(worker)) is not None

    async def _free_workers(self) -> list[TranscriptionServer]:
        """Their load is asked for now: what they said when they announced themselves may be out of date."""
        if self._workers is None:
            return []
        try:
            servers = [_as_server(worker) for worker in await self._workers.alive(WorkerKind.TRANSCRIPTION)]
        except Exception:
            log.exception("could not read the transcription workers, using this machine")
            return []
        loads = await asyncio.gather(*(self._load(server) for server in servers))
        free = [(load, server) for load, server in zip(loads, servers) if load is not None and load < 1]
        free.sort(key=lambda pair: (pair[0], pair[1].name))
        return [server for _, server in free]

    async def _load(self, server: TranscriptionServer) -> float | None:
        """From 0 (idle) to 1 (full); None when it cannot be used."""
        try:
            response = await self._client(server).get("/health", timeout=_HEALTH_TIMEOUT_S)
            body = response.raise_for_status().json()
            if body["engine"] != "faster-whisper" or not body["streaming"]:
                return None
            return body["sessions"] / body["max_sessions"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, ZeroDivisionError):
            return None

    def _client(self, server: TranscriptionServer) -> httpx.AsyncClient:
        if server.url not in self._clients:
            headers = {"Authorization": f"Bearer {self._key}"}
            self._clients[server.url] = httpx.AsyncClient(
                base_url=server.url, headers=headers, timeout=60, transport=self._transport
            )
        return self._clients[server.url]


def _as_server(worker: Worker) -> TranscriptionServer:
    return TranscriptionServer(worker.name, f"http://{worker.address}", f"ws://{worker.address}")
