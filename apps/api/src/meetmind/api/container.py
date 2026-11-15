"""Composition root: the only place that knows which adapter implements which port."""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from meetmind.infrastructure.asr.faster_whisper import FasterWhisperASR
from meetmind.infrastructure.auth.google import GoogleIdentityVerifier
from meetmind.infrastructure.bot.attendee import AttendeeBot
from meetmind.infrastructure.bot.fake import FakeBot
from meetmind.infrastructure.bot.router import PlatformBotRouter
from meetmind.infrastructure.bus.memory import MemoryBus
from meetmind.infrastructure.db.sql import SqlRepository
from meetmind.infrastructure.docproc.libreoffice import LibreOfficeProcessor
from meetmind.infrastructure.email.console import ConsoleEmailSender
from meetmind.infrastructure.email.smtp import SmtpEmailSender
from meetmind.infrastructure.export.docx import DocxExporter
from meetmind.infrastructure.export.markdown import MarkdownExporter
from meetmind.infrastructure.llm.demo import DemoLLM
from meetmind.infrastructure.meet.google import GoogleMeetRooms
from meetmind.infrastructure.meet.zoom import ZoomMeetRooms
from meetmind.infrastructure.llm.openai_compat import OpenAICompatLLM
from meetmind.infrastructure.storage.local import LocalStore
from meetmind.infrastructure.storage.minio_store import MinioStore
from meetmind.infrastructure.translate.demo import DemoTranslator
from meetmind.infrastructure.translate.llm import LLMTranslator
from meetmind.api.settings import Settings
from meetmind.domain.platforms import MEET, ZOOM
from meetmind.application.ports import ASR, LLM, EmailSender, IdentityVerifier, MeetingBot, MinutesExporter, ObjectStore, Translator
from meetmind.infrastructure.llm.prompts import PromptLibrary
from meetmind.application.services.access import AccessService
from meetmind.application.services.auth import AuthService
from meetmind.application.services.invitations import InvitationService
from meetmind.application.services.orgs import OrgService
from meetmind.application.services.documents import DocumentService
from meetmind.application.services.live_pipeline import LivePipeline
from meetmind.application.services.meetings import MeetingService
from meetmind.application.services.meet_rooms import MeetRoomService
from meetmind.application.services.minutes import MinutesService
from meetmind.application.services.post_meeting import PostMeetingService
from meetmind.application.services.presence import PresenceRegistry
from meetmind.application.services.presenter import PresenterService
from meetmind.application.services.recovery import recover_interrupted
from meetmind.application.services.translation import TranslationService

log = logging.getLogger(__name__)


_ZOOM_DEFAULTS = {
    "transcription_settings": {
        "meeting_closed_captions": {"zoom_language": os.environ.get("ZOOM_CAPTION_LANG", "Vietnamese"), "merge_consecutive_captions": True}
    },
    "bot_options": {"zoom_settings": {"sdk": "web"}},
}


def _bot(cfg: dict[str, Any]) -> MeetingBot:
    """Share the audio provider across Meet/Zoom. Caption mode keeps the legacy Zoom caption defaults."""
    zoom_defaults = (
        {"bot_options": {"zoom_settings": {"sdk": "web"}}}
        if cfg.get("transcript_source") == "whisper" else _ZOOM_DEFAULTS
    )
    zoom_cfg = cfg.get("zoom") or zoom_defaults
    meet = _bot_adapter({k: v for k, v in cfg.items() if k != "zoom"})
    zoom = _bot_adapter({k: v for k, v in {**cfg, **zoom_cfg}.items() if k != "zoom"})
    return PlatformBotRouter({MEET: meet, ZOOM: zoom})


def _bot_adapter(cfg: dict[str, Any]) -> MeetingBot:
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
            whisper_health_url=cfg.get("whisper_health_url", "http://localhost:8178/health") if source == "whisper" else None,
            streaming=source == "whisper" and bool(cfg.get("whisper_streaming", True)),
            whisper_api_key=cfg.get("whisper_api_key") or os.environ.get("WHISPER_API_KEY", ""),
            whisper_ws_base_url=cfg.get("whisper_ws_base_url") or os.environ.get("WHISPER_WS_BASE_URL", "ws://host.docker.internal:8178"),
        )
    raise ValueError(f"unknown bot adapter: {kind}")


def _asr(cfg: dict[str, Any]) -> ASR | None:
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


def _llm(cfg: dict[str, Any], prompts: PromptLibrary, model_key: str) -> LLM:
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


def _translator(cfg: dict[str, Any], realtime_llm: LLM) -> Translator:
    kind = cfg.get("adapter", "demo")
    if kind == "demo":
        return DemoTranslator()
    if kind == "llm":
        return LLMTranslator(realtime_llm, model_label=cfg.get("label", "llm"))
    raise ValueError(f"unknown translator adapter: {kind}")


def _store(cfg: dict[str, Any], data_dir: Path) -> ObjectStore:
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


def _mailer(cfg: dict[str, Any]) -> EmailSender:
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


@dataclass
class Container:
    settings: Settings
    config: dict[str, Any]
    repo: SqlRepository
    bus: MemoryBus
    presence: PresenceRegistry
    access: AccessService
    translation: TranslationService
    pipeline: LivePipeline
    store: ObjectStore
    mailer: EmailSender
    auth: AuthService
    identity: IdentityVerifier | None
    meet_rooms: MeetRoomService | None
    zoom_rooms: MeetRoomService | None
    orgs: OrgService
    meetings: MeetingService
    documents: DocumentService
    presenter: PresenterService
    minutes: MinutesService
    exporters: dict[str, MinutesExporter]
    finalize: Callable[[str], Awaitable[None]]
    release_bots: Callable[[], Awaitable[int]] | None = None
    _tasks: set[asyncio.Task] = field(default_factory=set)

    @property
    def shows_dev_codes(self) -> bool:
        """With the console mailer nothing is delivered, so the sign-in code is shown on screen instead."""
        return isinstance(self.mailer, ConsoleEmailSender)

    def spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def recover_interrupted(self) -> list[str]:
        return await recover_interrupted(self.repo, self.finalize, self.release_bots)

    async def close(self) -> None:
        await self.pipeline.shutdown()
        for task in list(self._tasks):
            task.cancel()
        await self.repo.dispose()


def build_container(settings: Settings, config: dict[str, Any]) -> Container:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    prompts = PromptLibrary(settings.prompts_dir)

    repo = SqlRepository(settings.database_url)
    bus = MemoryBus()
    presence = PresenceRegistry()
    access = AccessService(repo)

    bot = _bot(config["bot"])
    realtime_llm = _llm(config["llm"], prompts, "realtime_model")
    report_llm = _llm(config["llm"], prompts, "report_model")

    translator_cfg = config["translator"]
    translation = TranslationService(
        _translator(translator_cfg, realtime_llm),
        repo,
        bus,
        partials=bool(translator_cfg.get("partial", translator_cfg.get("adapter", "demo") != "demo")),
    )
    minutes = MinutesService(repo, report_llm, output_lang=config["minutes"].get("output_lang", "Vietnamese"))
    post_meeting = PostMeetingService(
        repo, bot, _asr(config["asr"]), minutes, bus, auto_minutes=bool(config["minutes"].get("auto", True))
    )
    pipeline = LivePipeline(bot, repo, bus, presence, translation, on_ended=post_meeting.finalize)

    store = _store(config["storage"], data_dir)
    mailer = _mailer(config["email"])
    invitations = InvitationService(repo, mailer)
    identity = (
        GoogleIdentityVerifier(settings.google_client_id, settings.google_allowed_domains) if settings.google_client_id else None
    )
    meet_rooms = (
        MeetRoomService(
            repo,
            access,
            GoogleMeetRooms(
                settings.google_client_id,
                settings.google_client_secret,
                f"{settings.public_api_url.rstrip('/')}/api/google/callback",
                settings.meet_access_type,
            ),
            settings.jwt_secret,
        )
        if settings.google_client_id and settings.google_client_secret
        else None
    )
    zoom_rooms = (
        MeetRoomService(
            repo,
            access,
            ZoomMeetRooms(
                settings.zoom_client_id,
                settings.zoom_client_secret,
                settings.zoom_redirect_uri or f"{settings.public_api_url.rstrip('/')}/api/zoom/callback",
            ),
            settings.jwt_secret,
        )
        if settings.zoom_client_id and settings.zoom_client_secret
        else None
    )
    email_code = {"on": True, "off": False}.get(settings.email_code.lower(), identity is None)

    return Container(
        settings=settings,
        config=config,
        repo=repo,
        bus=bus,
        presence=presence,
        access=access,
        translation=translation,
        pipeline=pipeline,
        store=store,
        mailer=mailer,
        auth=AuthService(repo, mailer, invitations, email_code_enabled=email_code),
        identity=identity,
        meet_rooms=meet_rooms,
        zoom_rooms=zoom_rooms,
        orgs=OrgService(repo, invitations, settings.app_url),
        meetings=MeetingService(repo, access, pipeline, bus, invitations, settings.app_url),
        documents=DocumentService(
            repo,
            store,
            LibreOfficeProcessor(),
            access,
            bus,
            max_bytes=settings.max_upload_mb * 1024 * 1024,
        ),
        presenter=PresenterService(repo, access, bus),
        minutes=minutes,
        exporters={"docx": DocxExporter(), "md": MarkdownExporter()},
        finalize=post_meeting.finalize,
        release_bots=getattr(bot, "release_orphans", None),
    )
