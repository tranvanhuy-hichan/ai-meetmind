from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import json
import secrets
import socket
import tempfile
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from meetmind_speech.engine import FasterWhisperEngine
from .announcer import Announcer
from .realtime import RealtimeSession

log = logging.getLogger(__name__)

# A draft is replaced a moment later, so it is never retried; a final sentence gets one second chance.
DRAFT_TEMPERATURES = (0.0,)
FINAL_TEMPERATURES = (0.0, 0.4)

CLEANUP_EVERY_SECONDS = 30
SESSION_IDLE_SECONDS = 600
MAX_MESSAGE_CHARS = 180000
UPLOAD_CHUNK_BYTES = 64 * 1024


class WhisperSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WHISPER_", env_file=("infra/config/env/main/main.env", "infra/config/env/transcription/transcription.env"), extra="ignore")

    api_key: str = ""
    model: str = "small"                           # a model name or a local faster-whisper/CTranslate2 model directory
    realtime_model: str = "base"                   # fast drafts; the main model above corrects the final sentence
    device: str = "cpu"
    compute_type: str = "int8"
    languages: str = "vi,en"                       # what people may speak, the expected one first; empty = any language
    beam_size: int = Field(default=1, ge=1, le=10)
    max_upload_mb: int = Field(default=10, ge=1, le=50)
    max_pending: int = Field(default=8, ge=1, le=64)
    partial_interval: float = Field(default=.35, ge=.15, le=2)
    silence_seconds: float = Field(default=.6, ge=.2, le=2)
    max_sessions: int = Field(default=16, ge=1, le=64)  # meetings at the same time
    # Set on a worker machine only: the main machine, and "IP:port" where it reaches this service.
    server_url: str = ""
    worker_address: str = ""
    worker_name: str = socket.gethostname()

    @property
    def language_list(self) -> list[str]:
        return [language.strip() for language in self.languages.split(",") if language.strip()]


class SessionRequest(BaseModel):
    language: str | None = None


class WhisperService:
    def __init__(self, settings: WhisperSettings, engine: FasterWhisperEngine, partial_engine: FasterWhisperEngine):
        self._settings = settings
        self._engine = engine
        self._partial_engine = partial_engine
        self._pending = 0
        self._inference_lock = asyncio.Lock()
        self._sessions: dict[str, RealtimeSession] = {}

    @asynccontextmanager
    async def lifespan(self, app: FastAPI):
        await asyncio.to_thread(self._engine.load)
        if self._partial_engine is not self._engine:
            await asyncio.to_thread(self._partial_engine.load)
        log.info("Local Whisper ready: model=%s device=%s", self._settings.model, self._settings.device)

        cleanup_task = asyncio.create_task(self._cleanup_sessions())
        background = [cleanup_task]
        announcer = build_announcer(self._settings)
        if announcer is not None:
            announce_task = asyncio.create_task(announcer.run())
            background.append(announce_task)

        try:
            yield
        finally:
            for task in background:
                task.cancel()
            if announcer is not None:
                await announcer.leave()
            closings = [session.close() for session in self._sessions.values()]
            await asyncio.gather(*background, *closings, return_exceptions=True)

    def health(self) -> dict:
        return {
            "ok": True,
            "engine": "faster-whisper",
            "model": self._settings.model,
            "device": self._settings.device,
            "streaming": True,
            "partial_interval": self._settings.partial_interval,
            "realtime_model": self._settings.realtime_model,
            "sessions": len(self._sessions),
            "max_sessions": self._settings.max_sessions,
        }

    def create_session(self, language: str | None) -> dict:
        if len(self._sessions) >= self._settings.max_sessions:
            raise HTTPException(503, 'Too many audio sessions')
        session_id = uuid.uuid4().hex
        session = RealtimeSession(
            self._decode_draft,
            language,
            self._settings.partial_interval,
            self._settings.silence_seconds,
            final_decode=self._decode_final,
        )
        self._sessions[session_id] = session
        return {'id': session_id, 'token': session.token}

    def read_session(self, session_id: str, after: int) -> dict:
        try:
            session = self._get_session(session_id)
            return session.read(after)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    def finish_session(self, session_id: str) -> dict:
        session = self._get_session(session_id)
        session.flush(finish=True)
        return {'ok': True}

    async def delete_session(self, session_id: str) -> dict:
        session = self._sessions.pop(session_id, None)
        if session is not None:
            await session.close()
        return {'ok': True}

    async def receive_audio(self, ws: WebSocket, session_id: str, token: str) -> None:
        session = self._sessions.get(session_id)
        if session is None or not secrets.compare_digest(token.encode(), session.token.encode()):
            await ws.close(code=4401)
            return

        await ws.accept()
        session.connections += 1
        try:
            while True:
                raw = await ws.receive_text()
                if len(raw) > MAX_MESSAGE_CHARS:
                    await ws.close(code=1009)
                    break
                _feed_message(session, raw)
        except WebSocketDisconnect:
            pass
        except (ValueError, KeyError, TypeError, AttributeError, binascii.Error):
            await ws.close(code=1008)
        finally:
            session.connections -= 1
            if not session.finishing and not session.error:
                session.flush()    # close the current utterance; a reconnect may continue the session

    async def transcribe(self, file: UploadFile, model: str, language: str | None, response_format: str) -> dict:
        if model != "local-whisper":
            raise HTTPException(400, "Use model=local-whisper; choose the actual model with WHISPER_MODEL")
        if response_format != "json":
            raise HTTPException(400, "Only response_format=json is supported")
        if self._pending >= self._settings.max_pending:
            raise HTTPException(503, "Whisper is busy; retry later", headers={"Retry-After": "2"})

        self._pending += 1
        try:
            segments = await self._transcribe_upload(file, language)
            texts = [segment.text for segment in segments]
            if segments:
                language = segments[0].lang
            return {"text": " ".join(texts), "language": language}
        finally:
            self._pending -= 1
            await file.close()

    async def _decode_draft(self, pcm: bytes, language: str | None):
        async with self._inference_lock:
            return await self._partial_engine.transcribe_pcm(pcm, language)

    async def _decode_final(self, pcm: bytes, language: str | None):
        async with self._inference_lock:
            return await self._engine.transcribe_pcm(pcm, language)

    async def _cleanup_sessions(self) -> None:
        while True:
            await asyncio.sleep(CLEANUP_EVERY_SECONDS)
            for session_id, session in list(self._sessions.items()):
                idle_seconds = time.monotonic() - session.last_access
                if idle_seconds > SESSION_IDLE_SECONDS:
                    self._sessions.pop(session_id, None)
                    await session.close()

    def _get_session(self, session_id: str) -> RealtimeSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise HTTPException(404, "Audio session expired")
        return session

    async def _transcribe_upload(self, file: UploadFile, language: str | None):
        # Ignore client filenames. PyAV detects the format from the file contents (Attendee sends MP3).
        with tempfile.TemporaryDirectory(prefix="meetmind-whisper-") as directory:
            path = Path(directory) / "audio"
            await self._save_upload(file, path)
            try:
                async with self._inference_lock:
                    return await self._engine.transcribe_file(str(path), language or None)
            except ValueError as exc:
                raise HTTPException(400, "Invalid audio or language") from exc
            except Exception as exc:
                log.exception("Local Whisper transcription failed")
                raise HTTPException(500, "Local Whisper transcription failed") from exc

    async def _save_upload(self, file: UploadFile, path: Path) -> None:
        max_bytes = self._settings.max_upload_mb * 1024 * 1024
        size = 0
        with path.open("wb") as target:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, "Audio exceeds upload limit")
                target.write(chunk)
        if not size:
            raise HTTPException(400, "Audio is empty")


def build_announcer(settings: WhisperSettings) -> Announcer | None:
    if not settings.server_url:
        return None
    if not settings.worker_address:
        raise ValueError("WHISPER_WORKER_ADDRESS is required together with WHISPER_SERVER_URL")
    return Announcer(settings.server_url, settings.api_key, settings.worker_name, settings.worker_address)


def create_app(settings: WhisperSettings | None = None, asr: FasterWhisperEngine | None = None) -> FastAPI:
    if settings is None:
        settings = WhisperSettings()
    if not settings.api_key:
        raise ValueError("WHISPER_API_KEY is required; run make whisper-setup")

    if asr is None:
        engine = _build_engine(settings, settings.model, FINAL_TEMPERATURES)
    else:
        engine = asr
    if asr is not None or settings.realtime_model == settings.model:
        partial_engine = engine
    else:
        partial_engine = _build_engine(settings, settings.realtime_model, DRAFT_TEMPERATURES)

    service = WhisperService(settings, engine, partial_engine)
    app = FastAPI(title="MeetMind local Whisper", lifespan=service.lifespan)
    bearer = HTTPBearer(auto_error=False)

    def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> None:
        if credentials is None or not secrets.compare_digest(credentials.credentials, settings.api_key):
            raise HTTPException(401, "Invalid Whisper API key", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/health")
    async def health() -> dict:
        return service.health()

    @app.post('/v1/realtime/sessions', dependencies=[Depends(authenticate)])
    async def create_session(body: SessionRequest):
        return service.create_session(body.language)

    @app.get('/v1/realtime/sessions/{session_id}', dependencies=[Depends(authenticate)])
    async def read_session(session_id: str, after: int = 0):
        return service.read_session(session_id, after)

    @app.post('/v1/realtime/sessions/{session_id}/finish', dependencies=[Depends(authenticate)])
    async def finish_session(session_id: str):
        return service.finish_session(session_id)

    @app.delete('/v1/realtime/sessions/{session_id}', dependencies=[Depends(authenticate)])
    async def delete_session(session_id: str):
        return await service.delete_session(session_id)

    @app.websocket('/v1/realtime/audio/{session_id}')
    async def audio_socket(ws: WebSocket, session_id: str, token: str = ''):
        await service.receive_audio(ws, session_id, token)

    @app.post("/v1/audio/transcriptions", dependencies=[Depends(authenticate)])
    async def transcribe(
        file: UploadFile = File(...),
        model: str = Form(...),
        language: str | None = Form(None),
        response_format: str = Form("json"),
    ) -> dict:
        return await service.transcribe(file, model, language, response_format)

    return app


def _build_engine(settings: WhisperSettings, model: str, temperatures: tuple[float, ...]) -> FasterWhisperEngine:
    return FasterWhisperEngine(
        model,
        settings.device,
        settings.compute_type,
        settings.beam_size,
        condition_on_previous_text=False,
        languages=settings.language_list,
        temperatures=temperatures,
    )


def _feed_message(session: RealtimeSession, raw: str) -> None:
    message = json.loads(raw)
    if message.get('trigger') != 'realtime_audio.per_participant':
        raise ValueError('Expected per-participant audio')
    data = message['data']
    if data.get('sample_rate') != 16000:
        raise ValueError('Audio must be mono PCM16 at 16000 Hz')

    pcm = base64.b64decode(data['chunk'], validate=True)
    speaker_id = str(data['participant_uuid'])
    speaker_name = data.get('participant_name') or 'Người nói'
    timestamp_ms = int(data['timestamp_ms'])
    session.feed(speaker_id, speaker_name, pcm, timestamp_ms)
