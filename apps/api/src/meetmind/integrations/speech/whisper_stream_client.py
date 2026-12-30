"""Client of the transcription service for audio this process captures itself (see `LiveKitBot`)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from meetmind.modules.live.models.transcript import Segment
from meetmind.integrations.speech.transcription_pool_client import TranscriptionPool

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000


class WhisperStream:
    """One transcription session: audio of every speaker goes in, segments come out."""

    def __init__(self, http: httpx.AsyncClient, socket_url: str, path: str):
        self._http = http
        self._socket_url = socket_url
        self._path = path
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
    def __init__(self, transcription: TranscriptionPool, language: str | None = None):
        self._transcription = transcription
        self._language = language

    async def open(self) -> WhisperStream:
        session = await self._transcription.open(self._language)
        socket_base = session.server.url.replace("http", "ws", 1)
        return WhisperStream(session.http, session.socket_url(socket_base), session.path)
