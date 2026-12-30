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
    url: str          # as this process reaches it
    audio_url: str    # as Attendee reaches it, which may be from inside a container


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
        self._api_key = api_key
        self._workers = workers
        self._transport = transport
        self._clients: dict[str, httpx.AsyncClient] = {}

    async def open(self, language: str | None = None) -> TranscriptionSession:
        if not self._api_key:
            raise RuntimeError("Thiếu WHISPER_API_KEY. Chạy make whisper-setup và khởi động lại backend.")
        servers = await self._free_workers()
        servers.append(self._local)
        for server in servers:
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
        server = _as_server(worker)
        load = await self._load(server)
        return load is not None

    async def _free_workers(self) -> list[TranscriptionServer]:
        if self._workers is None:
            return []
        try:
            workers = await self._workers.alive(WorkerKind.TRANSCRIPTION)
            servers = [_as_server(worker) for worker in workers]
        except Exception:
            log.exception("could not read the transcription workers, using this machine")
            return []

        checks = [self._load(server) for server in servers]
        loads = await asyncio.gather(*checks)

        free = []
        for load, server in zip(loads, servers):
            if load is not None and load < 1:
                free.append((load, server))
        free.sort(key=_by_load_then_name)
        return [server for _, server in free]

    async def _load(self, server: TranscriptionServer) -> float | None:
        client = self._client(server)
        try:
            response = await client.get("/health", timeout=_HEALTH_TIMEOUT_S)
            response.raise_for_status()
            body = response.json()
            if body["engine"] != "faster-whisper" or not body["streaming"]:
                return None
            return body["sessions"] / body["max_sessions"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, ZeroDivisionError):
            return None

    def _client(self, server: TranscriptionServer) -> httpx.AsyncClient:
        if server.url not in self._clients:
            headers = {"Authorization": f"Bearer {self._api_key}"}
            self._clients[server.url] = httpx.AsyncClient(
                base_url=server.url, headers=headers, timeout=60, transport=self._transport
            )
        return self._clients[server.url]


def _as_server(worker: Worker) -> TranscriptionServer:
    return TranscriptionServer(worker.name, f"http://{worker.address}", f"ws://{worker.address}")


def _by_load_then_name(candidate: tuple[float, TranscriptionServer]) -> tuple[float, str]:
    load, server = candidate
    return load, server.name
