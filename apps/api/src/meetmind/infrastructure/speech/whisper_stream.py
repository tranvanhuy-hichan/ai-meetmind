"""Client of the transcription service for audio this process captures itself (see `LiveKitBot`)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
from urllib.parse import quote

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from meetmind.domain.models import Segment

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000


class WhisperStream:
    """One transcription session: audio of every speaker goes in, segments come out."""

    def __init__(self, http: httpx.AsyncClient, socket_url: str, session_id: str):
        self._http = http
        self._socket_url = socket_url
        self._path = f"/v1/realtime/sessions/{session_id}"
        self._socket: ClientConnection | None = None
        self._connecting = asyncio.Lock()
        self._cursor = 0

    async def send(self, speaker_id: str, speaker_name: str, pcm: bytes, timestamp_ms: int) -> None:
        """Audio that cannot be delivered is dropped: live captions are worth more than late ones."""
        message = json.dumps(
            {
                "trigger": "realtime_audio.per_participant",
                "data": {
                    "participant_uuid": speaker_id,
                    "participant_name": speaker_name,
                    "chunk": base64.b64encode(pcm).decode(),
                    "sample_rate": SAMPLE_RATE,
                    "timestamp_ms": timestamp_ms,
                },
            }
        )
        try:
            socket = await self._connected()
            await socket.send(message)
        except (OSError, WebSocketException):
            log.warning("lost the transcription socket, reconnecting on the next audio chunk")
            self._socket = None

    async def read(self, meeting_id: str) -> tuple[list[Segment], bool]:
        """New segments since the last call, and whether everything has been transcribed after `finish`."""
        response = await self._http.get(self._path, params={"after": self._cursor})
        response.raise_for_status()
        body = response.json()
        if body["error"]:
            raise RuntimeError(body["error"])
        self._cursor = body["cursor"]
        segments = [Segment(**{**event["segment"], "meeting_id": meeting_id}) for event in body["events"]]
        return segments, bool(body["finished"])

    async def finish(self) -> None:
        """No more audio will come; what is still queued gets transcribed."""
        response = await self._http.post(f"{self._path}/finish")
        response.raise_for_status()

    async def close(self) -> None:
        if self._socket is not None:
            await self._socket.close()
        try:
            await self._http.delete(self._path)
        except httpx.HTTPError:
            log.warning("could not release a transcription session, it expires by itself")

    async def _connected(self) -> ClientConnection:
        async with self._connecting:
            if self._socket is None:
                self._socket = await connect(self._socket_url)
            return self._socket


class WhisperClient:
    def __init__(self, base_url: str, api_key: str, language: str | None = None, http: httpx.AsyncClient | None = None):
        self._base_url = base_url.rstrip("/")
        self._language = language
        self._http = http or httpx.AsyncClient(
            base_url=self._base_url, headers={"Authorization": f"Bearer {api_key}"}, timeout=30
        )

    async def open(self) -> WhisperStream:
        try:
            response = await self._http.post("/v1/realtime/sessions", json={"language": self._language})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RuntimeError("Dịch vụ phiên âm chưa sẵn sàng. Chạy make whisper-start trước.") from exc
        session = response.json()
        socket_base = self._base_url.replace("http", "ws", 1)
        token = quote(session["token"], safe="")
        socket_url = f"{socket_base}/v1/realtime/audio/{session['id']}?token={token}"
        return WhisperStream(self._http, socket_url, session["id"])
