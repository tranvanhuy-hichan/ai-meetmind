"""Builds the adapters that the configuration file asks for."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Awaitable, Callable

from meetmind.modules.live.live_ports import ASR, MeetingBot, Translator, WorkerRegistry
from meetmind.modules.question.question_ports import Embedder
from meetmind.common.ports import LLM, EmailSender, ObjectStore
from meetmind.modules.meeting.platform_model import LIVEKIT, MEET, ZOOM
from meetmind.integrations.speech.faster_whisper_client import FasterWhisperASR
from meetmind.integrations.bot.attendee_bot_client import AttendeeBot
from meetmind.integrations.bot.fake_bot_client import FakeBot
from meetmind.integrations.bot.livekit_bot_client import LiveKitBot
from meetmind.integrations.bot.bot_router_client import PlatformBotRouter
from meetmind.integrations.email.console_email_client import ConsoleEmailSender
from meetmind.integrations.email.smtp_email_client import SmtpEmailSender
from meetmind.integrations.llm.demo_llm_client import DemoLLM
from meetmind.integrations.llm.embedding_client import DemoEmbedder, OpenAICompatEmbedder
from meetmind.integrations.llm.openai_llm_client import OpenAICompatLLM
from meetmind.integrations.llm.prompt_library import PromptLibrary
from meetmind.integrations.meet.livekit_room_client import LiveKitRooms
from meetmind.integrations.speech.transcription_pool_client import TranscriptionPool, TranscriptionServer
from meetmind.integrations.speech.whisper_stream_client import WhisperClient
from meetmind.integrations.storage.local_storage_client import LocalStore
from meetmind.integrations.storage.minio_storage_client import MinioStore
from meetmind.integrations.translate.demo_translator_client import DemoTranslator
from meetmind.integrations.translate.llm_translator_client import LLMTranslator

_WHISPER_HEALTH_URL = "http://localhost:8178/health"

_ZOOM_DEFAULTS = {
    "transcription_settings": {
        "meeting_closed_captions": {"zoom_language": os.environ.get("ZOOM_CAPTION_LANG", "Vietnamese"), "merge_consecutive_captions": True}
    },
    "bot_options": {"zoom_settings": {"sdk": "web"}},
}


def transcription_key(cfg: dict[str, Any]) -> str:
    return cfg.get("whisper_api_key") or os.environ.get("WHISPER_API_KEY", "")


def build_transcription(cfg: dict[str, Any], workers: WorkerRegistry | None = None) -> TranscriptionPool:
    """`cfg` is the bot section: it names the transcription service of this machine."""
    audio_url = cfg.get("whisper_ws_base_url") or os.environ.get("WHISPER_WS_BASE_URL", "ws://host.docker.internal:8178")
    local = TranscriptionServer(
        name="this machine",
        url=cfg.get("whisper_health_url", _WHISPER_HEALTH_URL).removesuffix("/health"),
        audio_url=audio_url.rstrip("/"),
    )
    return TranscriptionPool(local, transcription_key(cfg), workers)


def build_bot(
    cfg: dict[str, Any],
    livekit: LiveKitRooms | None = None,
    transcription: TranscriptionPool | None = None,
    is_same_room: Callable[[str], Awaitable[bool]] | None = None,
) -> MeetingBot:
    """Share the audio provider across Meet/Zoom. Caption mode keeps the legacy Zoom caption defaults."""
    zoom_defaults = (
        {"bot_options": {"zoom_settings": {"sdk": "web"}}}
        if cfg.get("transcript_source") == "whisper" else _ZOOM_DEFAULTS
    )
    zoom_cfg = cfg.get("zoom") or zoom_defaults
    transcription = transcription or build_transcription(cfg)
    meet = _bot_adapter({k: v for k, v in cfg.items() if k != "zoom"}, transcription)
    zoom = _bot_adapter({k: v for k, v in {**cfg, **zoom_cfg}.items() if k != "zoom"}, transcription)
    bots = {MEET: meet, ZOOM: zoom}
    if livekit is not None:
        bots[LIVEKIT] = _livekit_bot(cfg, livekit, transcription, is_same_room)
    return PlatformBotRouter(bots)


def _livekit_bot(
    cfg: dict[str, Any],
    rooms: LiveKitRooms,
    transcription: TranscriptionPool,
    is_same_room: Callable[[str], Awaitable[bool]] | None,
) -> MeetingBot:
    if cfg.get("adapter", "fake") == "fake":
        return _bot_adapter(cfg, transcription)
    return LiveKitBot(rooms, WhisperClient(transcription, cfg.get("whisper_language")), is_same_room=is_same_room)


def _bot_adapter(cfg: dict[str, Any], pool: TranscriptionPool) -> MeetingBot:
    kind = cfg.get("adapter", "fake")
    if kind == "fake":
        return FakeBot(speed=float(cfg.get("speed", 1.0)), gap_s=float(cfg.get("gap_s", 3.0)))
    if kind == "attendee":
        source = cfg.get("transcript_source", "caption")
        if source not in {"caption", "whisper"}:
            raise ValueError(f"unknown transcript source: {source}")
        transcription = cfg.get("transcription_settings")
        if source == "whisper":
            # Attendee sends per-speaker audio to our local OpenAI-compatible service.
            # Do not let legacy Meet/Zoom caption settings override the audio provider.
            transcription = {"openai": {"model": "local-whisper"}}
            if cfg.get("whisper_language"):
                transcription["openai"]["language"] = cfg["whisper_language"]
        return AttendeeBot(
            base_url=cfg["base_url"],
            api_key=cfg["api_key"],
            bot_name=cfg.get("bot_name", "MeetMind"),
            poll_interval_s=float(cfg.get("poll_interval_s", 0.5)),
            stable_s=float(cfg.get("stable_s", 1.5)),
            bot_options=cfg.get("bot_options"),
            transcription_settings=transcription,
            transcript_source="whisper" if source == "whisper" else "attendee",
            final_segments=source == "whisper",
            streaming=source == "whisper" and bool(cfg.get("whisper_streaming", True)),
            transcription=pool if source == "whisper" else None,
        )
    raise ValueError(f"unknown bot adapter: {kind}")


def build_asr(cfg: dict[str, Any]) -> ASR | None:
    kind = cfg.get("adapter", "none")
    if kind == "none":
        return None
    if kind == "faster_whisper":
        return FasterWhisperASR(
            model=cfg.get("model", "small"),
            device=cfg.get("device", "auto"),
            compute_type=cfg.get("compute_type", "int8"),
        )
    raise ValueError(f"unknown asr adapter: {kind}")


def build_llm(cfg: dict[str, Any], prompts: PromptLibrary, model_key: str) -> LLM:
    kind = cfg.get("adapter", "demo")
    if kind == "demo":
        return DemoLLM()
    if kind == "openai_compat":
        return OpenAICompatLLM(
            prompts=prompts,
            base_url=cfg["base_url"],
            model=cfg[model_key],
            api_key=cfg.get("api_key", ""),
            timeout_s=float(cfg.get("timeout_s", 120)),
            max_tokens=cfg.get("max_tokens"),
        )
    raise ValueError(f"unknown llm adapter: {kind}")


def build_embedder(cfg: dict[str, Any]) -> Embedder:
    if cfg.get("adapter", "demo") == "demo":
        return DemoEmbedder()
    return OpenAICompatEmbedder(
        base_url=cfg["base_url"],
        model=cfg.get("embed_model", "bge-m3"),
        api_key=cfg.get("api_key", ""),
        timeout_s=float(cfg.get("timeout_s", 120)),
    )


def build_translator(cfg: dict[str, Any], realtime_llm: LLM) -> Translator:
    kind = cfg.get("adapter", "demo")
    if kind == "demo":
        return DemoTranslator()
    if kind == "llm":
        return LLMTranslator(realtime_llm, model_label=cfg.get("label", "llm"))
    raise ValueError(f"unknown translator adapter: {kind}")


def build_store(cfg: dict[str, Any], data_dir: Path) -> ObjectStore:
    kind = cfg.get("adapter", "local")
    if kind == "local":
        return LocalStore(data_dir / "files")
    if kind == "minio":
        return MinioStore(
            endpoint=cfg["endpoint"],
            access_key=cfg["access_key"],
            secret_key=cfg["secret_key"],
            bucket=cfg.get("bucket", "meetmind"),
            secure=bool(cfg.get("secure", False)),
        )
    raise ValueError(f"unknown storage adapter: {kind}")


def build_mailer(cfg: dict[str, Any]) -> EmailSender:
    kind = cfg.get("adapter", "console")
    if kind == "console":
        return ConsoleEmailSender()
    if kind == "smtp":
        return SmtpEmailSender(
            host=cfg["host"],
            port=int(cfg.get("port", 587)),
            sender=cfg["sender"],
            sender_name=cfg.get("sender_name", "MeetMind"),
            username=cfg.get("username", ""),
            password=cfg.get("password", ""),
            use_ssl=bool(cfg.get("use_ssl", False)),
        )
    raise ValueError(f"unknown email adapter: {kind}")
