"""Local Whisper service for Attendee's OpenAI-compatible transcription provider.

Run separately from the main API: uvicorn meetmind_transcription.app:create_app --factory --port 8178
No OpenAI account or external transcription API is involved.
"""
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


class WhisperSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WHISPER_", env_file=(".env", "config/env/transcription.env"), extra="ignore")

    api_key: str = ""
    model: str = "small"  # a model name or a local faster-whisper/CTranslate2 model directory
    realtime_model: str = "base"  # fast drafts; the main model above corrects the final sentence
    device: str = "cpu"
    compute_type: str = "int8"
    languages: str = "vi,en"  # what people may speak, the expected one first; empty = any language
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


def build_announcer(settings: WhisperSettings) -> Announcer | None:
    if not settings.server_url:
        return None
    if not settings.worker_address:
        raise ValueError("WHISPER_WORKER_ADDRESS is required together with WHISPER_SERVER_URL")
    return Announcer(settings.server_url, settings.api_key, settings.worker_name, settings.worker_address)


def create_app(settings: WhisperSettings | None = None, asr: FasterWhisperEngine | None = None) -> FastAPI:
    settings = settings or WhisperSettings()
    if not settings.api_key:
        raise ValueError("WHISPER_API_KEY is required; run make whisper-setup")
    engine = asr or FasterWhisperEngine(
        settings.model, settings.device, settings.compute_type, settings.beam_size,
        condition_on_previous_text=False, languages=settings.language_list, temperatures=FINAL_TEMPERATURES,
    )
    partial_engine = (engine if asr is not None or settings.realtime_model == settings.model else
                      FasterWhisperEngine(settings.realtime_model, settings.device, settings.compute_type,
                                       settings.beam_size, condition_on_previous_text=False,
                                       languages=settings.language_list, temperatures=DRAFT_TEMPERATURES))
    pending = 0
    inference_lock = asyncio.Lock()
    sessions: dict[str, RealtimeSession] = {}

    async def decode_pcm(pcm: bytes, language: str | None):
        async with inference_lock:
            return await partial_engine.transcribe_pcm(pcm, language)

    async def decode_final_pcm(pcm: bytes, language: str | None):
        async with inference_lock:
            return await engine.transcribe_pcm(pcm, language)

    async def cleanup_sessions():
        while True:
            await asyncio.sleep(30)
            for session_id, session in list(sessions.items()):
                if time.monotonic() - session.last_access > 600:
                    sessions.pop(session_id, None)
                    await session.close()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await asyncio.to_thread(engine.load)
        if partial_engine is not engine:
            await asyncio.to_thread(partial_engine.load)
        log.info("Local Whisper ready: model=%s device=%s", settings.model, settings.device)
        background = [asyncio.create_task(cleanup_sessions())]
        announcer = build_announcer(settings)
        if announcer is not None:
            background.append(asyncio.create_task(announcer.run()))
        try:
            yield
        finally:
            for task in background:
                task.cancel()
            if announcer is not None:
                await announcer.leave()
            await asyncio.gather(*background, *(s.close() for s in sessions.values()), return_exceptions=True)

    app = FastAPI(title="MeetMind local Whisper", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> None:
        if credentials is None or not secrets.compare_digest(credentials.credentials, settings.api_key):
            raise HTTPException(401, "Invalid Whisper API key", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True, "engine": "faster-whisper", "model": settings.model, "device": settings.device,
                "streaming": True, "partial_interval": settings.partial_interval,
                "realtime_model": settings.realtime_model,
                "sessions": len(sessions), "max_sessions": settings.max_sessions}

    def get_session(session_id: str) -> RealtimeSession:
        if session_id not in sessions:
            raise HTTPException(404, "Audio session expired")
        return sessions[session_id]

    @app.post('/v1/realtime/sessions', dependencies=[Depends(authenticate)])
    async def create_session(body: SessionRequest):
        if len(sessions) >= settings.max_sessions:
            raise HTTPException(503, 'Too many audio sessions')
        session_id = uuid.uuid4().hex
        session = RealtimeSession(decode_pcm, body.language, settings.partial_interval, settings.silence_seconds,
                                  final_decode=decode_final_pcm)
        sessions[session_id] = session
        return {'id': session_id, 'token': session.token}

    @app.get('/v1/realtime/sessions/{session_id}', dependencies=[Depends(authenticate)])
    async def read_session(session_id: str, after: int = 0):
        try:
            return get_session(session_id).read(after)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post('/v1/realtime/sessions/{session_id}/finish', dependencies=[Depends(authenticate)])
    async def finish_session(session_id: str):
        get_session(session_id).flush(finish=True)
        return {'ok': True}

    @app.delete('/v1/realtime/sessions/{session_id}', dependencies=[Depends(authenticate)])
    async def delete_session(session_id: str):
        session = sessions.pop(session_id, None)
        if session:
            await session.close()
        return {'ok': True}

    @app.websocket('/v1/realtime/audio/{session_id}')
    async def audio_socket(ws: WebSocket, session_id: str, token: str = ''):
        session = sessions.get(session_id)
        if session is None or not secrets.compare_digest(token.encode(), session.token.encode()):
            await ws.close(code=4401)
            return
        await ws.accept()
        session.connections += 1
        try:
            while True:
                raw = await ws.receive_text()
                if len(raw) > 180000:
                    await ws.close(code=1009)
                    break
                message = json.loads(raw)
                if message.get('trigger') != 'realtime_audio.per_participant':
                    raise ValueError('Expected per-participant audio')
                data = message['data']
                if data.get('sample_rate') != 16000:
                    raise ValueError('Audio must be mono PCM16 at 16000 Hz')
                pcm = base64.b64decode(data['chunk'], validate=True)
                session.feed(str(data['participant_uuid']), data.get('participant_name') or 'Người nói',
                             pcm, int(data['timestamp_ms']))
        except WebSocketDisconnect:
            pass
        except (ValueError, KeyError, TypeError, AttributeError, binascii.Error):
            await ws.close(code=1008)
        finally:
            session.connections -= 1
            if not session.finishing and not session.error:
                session.flush()  # close the current utterance; a reconnect may continue the session

    @app.post("/v1/audio/transcriptions", dependencies=[Depends(authenticate)])
    async def transcribe(
        file: UploadFile = File(...),
        model: str = Form(...),
        language: str | None = Form(None),
        response_format: str = Form("json"),
    ) -> dict:
        nonlocal pending
        if model != "local-whisper":
            raise HTTPException(400, "Use model=local-whisper; choose the actual model with WHISPER_MODEL")
        if response_format != "json":
            raise HTTPException(400, "Only response_format=json is supported")
        if pending >= settings.max_pending:
            raise HTTPException(503, "Whisper is busy; retry later", headers={"Retry-After": "2"})
        pending += 1
        try:
            # Ignore client filenames. PyAV detects the format from the file contents (Attendee sends MP3).
            with tempfile.TemporaryDirectory(prefix="meetmind-whisper-") as directory:
                path = Path(directory) / "audio"
                size = 0
                with path.open("wb") as target:
                    while chunk := await file.read(64 * 1024):
                        size += len(chunk)
                        if size > settings.max_upload_mb * 1024 * 1024:
                            raise HTTPException(413, "Audio exceeds upload limit")
                        target.write(chunk)
                if not size:
                    raise HTTPException(400, "Audio is empty")
                try:
                    async with inference_lock:
                        segments = await engine.transcribe_file(str(path), language or None)
                except ValueError as exc:
                    raise HTTPException(400, "Invalid audio or language") from exc
                except Exception as exc:
                    log.exception("Local Whisper transcription failed")
                    raise HTTPException(500, "Local Whisper transcription failed") from exc
            return {"text": " ".join(segment.text for segment in segments),
                    "language": segments[0].lang if segments else language}
        finally:
            pending -= 1
            await file.close()

    return app
