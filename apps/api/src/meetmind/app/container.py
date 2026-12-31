from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from meetmind.app.adapters import (
    build_asr,
    build_bot,
    build_embedder,
    build_llm,
    build_mailer,
    build_store,
    build_transcription,
    build_translator,
    chat_settings,
    transcription_key,
)
from meetmind.app.database import Database
from meetmind.app.settings import Settings
from meetmind.app.shared_state import SharedState, build_shared_state
from meetmind.common.ports import LLM, EmailSender, EventBus, ObjectStore
from meetmind.integrations.docproc.pdf_text import read_pdf_text
from meetmind.integrations.audio.ffmpeg_encoder import FfmpegEncoder
from meetmind.integrations.auth.google_identity_client import GoogleIdentityVerifier
from meetmind.integrations.docproc.libreoffice_client import LibreOfficeProcessor
from meetmind.integrations.email.console_email_client import ConsoleEmailSender
from meetmind.integrations.export.docx_exporter import DocxExporter
from meetmind.integrations.export.markdown_exporter import MarkdownExporter
from meetmind.integrations.gateway_client import GatewayWorkers
from meetmind.integrations.llm.prompt_library import PromptLibrary
from meetmind.integrations.meet.google_meet_client import GoogleMeetRooms
from meetmind.integrations.meet.livekit_room_client import LiveKitRooms
from meetmind.integrations.meet.zoom_client import ZoomMeetRooms
from meetmind.integrations.speech.transcription_pool_client import TranscriptionPool
from meetmind.modules.auth.ports.auth import IdentityVerifier
from meetmind.modules.auth.repositories.auth import UserRepository
from meetmind.modules.auth.services.auth import AuthService
from meetmind.modules.chat.repositories.chat import ChatRepository
from meetmind.modules.chat.services.chat import ChatService
from meetmind.modules.document.repositories.document import DocumentRepository
from meetmind.modules.document.services.document import DocumentService
from meetmind.modules.guest.repositories.guest import GuestRepository
from meetmind.modules.guest.services.guest import GuestService
from meetmind.modules.live.models.worker import parse_worker
from meetmind.modules.live.ports.live import MeetingBot
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.live.services.pipeline import LivePipeline
from meetmind.modules.live.services.translation import TranslationService
from meetmind.modules.live.services.worker import WorkerAnnouncer
from meetmind.modules.meeting.repositories.index import MeetingIndexRepository
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.meeting.services.directory import MeetingDirectory
from meetmind.modules.meeting.services.meeting import MeetingService
from meetmind.modules.meeting.services.recovery import RecoveryService
from meetmind.modules.minutes.ports.minutes import MinutesExporter
from meetmind.modules.minutes.repositories.minutes import MinutesRepository
from meetmind.modules.minutes.services.minutes import MinutesService
from meetmind.modules.minutes.services.post_meeting import PostMeetingService
from meetmind.modules.organization.repositories.organization import OrganizationRepository
from meetmind.modules.organization.services.invitation import InvitationService
from meetmind.modules.organization.services.organization import OrgService
from meetmind.modules.poll.repositories.poll import PollRepository
from meetmind.modules.poll.services.poll import PollService
from meetmind.modules.question.repositories.question import VectorRepository
from meetmind.modules.question.services.context import MeetingContext
from meetmind.modules.question.services.question import QuestionService
from meetmind.modules.recording.repositories.recording import RecordingRepository
from meetmind.modules.recording.services.recording import RecordingArchive, RecordingControl
from meetmind.modules.reminder.services.reminder import ReminderService
from meetmind.modules.room.services.hand import HandService
from meetmind.modules.room.services.presence import PresenceRegistry
from meetmind.modules.room.services.presenter import PresenterService
from meetmind.modules.task.repositories.task import TaskRepository
from meetmind.modules.task.services.task import TaskService
from meetmind.modules.video_room.services.meet_room import MeetRoomService
from meetmind.modules.video_room.services.video_room import VideoRoomService

log = logging.getLogger(__name__)

_TRACKING_LEASE = "older-minutes"    # leases are named by meeting id; this name cannot be one


@dataclass
class Container:
    settings: Settings
    config: dict[str, Any]
    database: Database
    user_repository: UserRepository
    organization_repository: OrganizationRepository
    meeting_repository: MeetingRepository
    document_repository: DocumentRepository
    transcript_repository: TranscriptRepository
    minutes_repository: MinutesRepository
    shared: SharedState
    bus: EventBus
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
    video_rooms: VideoRoomService | None
    orgs: OrgService
    meetings: MeetingService
    directory: MeetingDirectory
    documents: DocumentService
    recordings: RecordingArchive
    recorder: RecordingControl
    recordings_dir: Path
    presenter: PresenterService
    hands: HandService
    guests: GuestService
    chat: ChatService
    polls: PollService
    minutes: MinutesService
    questions: QuestionService
    tasks: TaskService
    reminders: ReminderService
    exporters: dict[str, MinutesExporter]
    finalize: Callable[[str], Awaitable[None]]
    recovery: RecoveryService
    transcription: TranscriptionPool
    transcription_key: str
    announcer: WorkerAnnouncer | None
    gateway: GatewayWorkers | None
    _tasks: set[asyncio.Task] = field(default_factory=set)

    @property
    def shows_dev_codes(self) -> bool:
        return isinstance(self.mailer, ConsoleEmailSender)

    def spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def open(self) -> None:
        await self.database.create_schema()
        await self.store.ensure_ready()
        await self.shared.open()
        self.pipeline.open()
        self.spawn(self._track_older_minutes())
        self.spawn(self.recovery.run())
        self.spawn(self.reminders.run())
        self.spawn(self.recordings.resume(self.recordings_dir, self.shared.leases))
        if self.announcer is not None:
            self.spawn(self.announcer.run())
        if self.gateway is not None:
            self.spawn(self.gateway.run())

    async def _track_older_minutes(self) -> None:
        if not await self.shared.leases.acquire(_TRACKING_LEASE):
            return    # another process is doing it
        try:
            await self.minutes.track_older_minutes()
        finally:
            await self.shared.leases.release(_TRACKING_LEASE)

    async def close(self) -> None:
        await self.pipeline.shutdown()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self.announcer is not None:
            await self.announcer.stop()
        await self.shared.close()
        await self.database.dispose()


def build_container(settings: Settings, config: dict[str, Any]) -> Container:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    prompts = PromptLibrary(settings.prompts_dir)

    database = Database(settings.database_url)
    user_repository = UserRepository(database.session)
    organization_repository = OrganizationRepository(database.session)
    meeting_repository = MeetingRepository(database.session)
    document_repository = DocumentRepository(database.session)
    transcript_repository = TranscriptRepository(database.session)
    minutes_repository = MinutesRepository(database.session)
    shared = build_shared_state(settings)
    bus = shared.bus
    presence = PresenceRegistry(shared.presence)
    access = AccessService(meeting_repository)

    livekit = _build_livekit_rooms(settings)
    transcription = build_transcription(config["bot"], shared.workers)
    bot = _build_meeting_bot(config, meeting_repository, livekit, transcription)
    llm_settings = chat_settings(config["llm"])
    realtime_effort = llm_settings.get("realtime_reasoning_effort")
    realtime_llm = build_llm(llm_settings, prompts, "realtime_model", realtime_effort)
    report_effort = llm_settings.get("report_reasoning_effort")
    report_llm = build_llm(llm_settings, prompts, "report_model", report_effort)

    translation = _build_translation(config, realtime_llm, transcript_repository, bus)
    task_repository = TaskRepository(database.session)
    output_language = config["minutes"].get("output_lang", "Vietnamese")
    minutes = MinutesService(
        meeting_repository,
        transcript_repository,
        minutes_repository,
        report_llm,
        task_repository,
        output_lang=output_language,
    )
    asr = build_asr(config["asr"])
    auto_minutes = bool(config["minutes"].get("auto", True))
    post_meeting = PostMeetingService(
        meeting_repository,
        transcript_repository,
        bot,
        asr,
        minutes,
        bus,
        auto_minutes=auto_minutes,
    )
    store = build_store(config["storage"], data_dir)
    recording_repository = RecordingRepository(database.session)
    encoder = FfmpegEncoder()
    recordings = RecordingArchive(recording_repository, access, store, encoder, bus)
    recordings_dir = data_dir / "recordings"
    pipeline = LivePipeline(
        bot,
        meeting_repository,
        transcript_repository,
        bus,
        presence,
        translation,
        shared.leases,
        on_ended=post_meeting.finalize,
        recordings_dir=recordings_dir,
        on_recorded=recordings.save,
    )
    recovery = RecoveryService(meeting_repository, shared.leases, post_meeting.finalize, bot.release_orphans)

    mailer = build_mailer(config["email"])
    invitations = InvitationService(organization_repository, meeting_repository, mailer)
    identity = _build_identity_verifier(settings)
    meet_rooms = _build_google_meet_rooms(settings, meeting_repository, access)
    zoom_rooms = _build_zoom_rooms(settings, meeting_repository, access)
    email_code_enabled = _is_email_code_enabled(settings, identity)

    recorder = RecordingControl(recording_repository, access, pipeline, bus)
    auth = AuthService(
        user_repository,
        organization_repository,
        mailer,
        invitations,
        email_code_enabled=email_code_enabled,
    )
    video_rooms = _build_video_rooms(access, livekit)
    orgs = OrgService(organization_repository, invitations, settings.app_url)
    meeting_index_repository = MeetingIndexRepository(database.session)
    directory = MeetingDirectory(meeting_index_repository, organization_repository, minutes_repository, presence)
    meetings = MeetingService(
        organization_repository,
        meeting_repository,
        access,
        pipeline,
        bus,
        invitations,
        settings.app_url,
    )
    document_processor = LibreOfficeProcessor()
    documents = DocumentService(
        document_repository,
        store,
        document_processor,
        access,
        bus,
        max_bytes=settings.max_upload_mb * 1024 * 1024,
    )
    presenter = PresenterService(meeting_repository, document_repository, bus, shared.presenters, presence)
    hands = HandService(bus, shared.hands, presence)
    guest_repository = GuestRepository(database.session)
    guests = GuestService(user_repository, meeting_repository, access, guest_repository, bus)
    chat_repository = ChatRepository(database.session)
    chat = ChatService(chat_repository, access, bus)
    embedder = build_embedder(config["llm"])
    vector_repository = VectorRepository(database.session)
    poll_repository = PollRepository(database.session)
    meeting_context = MeetingContext(
        meeting_repository,
        document_repository,
        chat_repository,
        poll_repository,
        store,
        read_pdf_text,
        max_chars=llm_settings.get("question_extra_chars", 1500),
    )
    questions = QuestionService(
        transcript_repository,
        minutes_repository,
        access,
        report_llm,
        embedder,
        vector_repository,
        meeting_context,
        check_answers=llm_settings.get("check_answers", True),
        context_chars=llm_settings.get("question_context_chars", 5000),
    )
    polls = PollService(poll_repository, access, bus)
    tasks = TaskService(task_repository, access)
    reminders = ReminderService(
        organization_repository,
        meeting_repository,
        task_repository,
        mailer,
        settings.app_url,
    )
    exporters = {"docx": DocxExporter(), "md": MarkdownExporter()}
    worker_key = transcription_key(config["bot"])
    announcer = _build_announcer(settings, shared)
    gateway = _build_gateway(settings, shared)

    return Container(
        settings=settings,
        config=config,
        database=database,
        user_repository=user_repository,
        organization_repository=organization_repository,
        meeting_repository=meeting_repository,
        document_repository=document_repository,
        transcript_repository=transcript_repository,
        minutes_repository=minutes_repository,
        shared=shared,
        bus=bus,
        presence=presence,
        access=access,
        translation=translation,
        pipeline=pipeline,
        store=store,
        recordings=recordings,
        recorder=recorder,
        recordings_dir=recordings_dir,
        mailer=mailer,
        auth=auth,
        identity=identity,
        meet_rooms=meet_rooms,
        zoom_rooms=zoom_rooms,
        video_rooms=video_rooms,
        orgs=orgs,
        directory=directory,
        meetings=meetings,
        documents=documents,
        presenter=presenter,
        hands=hands,
        guests=guests,
        chat=chat,
        questions=questions,
        polls=polls,
        minutes=minutes,
        tasks=tasks,
        reminders=reminders,
        exporters=exporters,
        finalize=post_meeting.finalize,
        recovery=recovery,
        transcription=transcription,
        transcription_key=worker_key,
        announcer=announcer,
        gateway=gateway,
    )


def _build_livekit_rooms(settings: Settings) -> LiveKitRooms | None:
    if not settings.livekit_url:
        return None
    if not settings.livekit_api_key:
        return None
    if not settings.livekit_api_secret:
        return None
    return LiveKitRooms(settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret)


def _build_meeting_bot(
    config: dict[str, Any],
    meeting_repository: MeetingRepository,
    livekit: LiveKitRooms | None,
    transcription: TranscriptionPool,
) -> MeetingBot:
    async def is_same_room(meeting_id: str) -> bool:
        meeting = await meeting_repository.get_meeting(meeting_id)
        if meeting is None:
            return False
        return meeting.same_room

    return build_bot(config["bot"], livekit, transcription, is_same_room)


def _build_translation(
    config: dict[str, Any],
    realtime_llm: LLM,
    transcript_repository: TranscriptRepository,
    bus: EventBus,
) -> TranslationService:
    translator_config = config["translator"]
    translator = build_translator(translator_config, realtime_llm)
    is_real_translator = translator_config.get("adapter", "demo") != "demo"
    partials = bool(translator_config.get("partial", is_real_translator))
    return TranslationService(translator, transcript_repository, bus, partials=partials)


def _build_identity_verifier(settings: Settings) -> GoogleIdentityVerifier | None:
    if not settings.google_client_id:
        return None
    return GoogleIdentityVerifier(settings.google_client_id, settings.google_allowed_domains)


def _build_google_meet_rooms(
    settings: Settings,
    meeting_repository: MeetingRepository,
    access: AccessService,
) -> MeetRoomService | None:
    if not settings.google_client_id:
        return None
    if not settings.google_client_secret:
        return None

    redirect_uri = _api_url(settings, "/api/google/callback")
    google_rooms = GoogleMeetRooms(
        settings.google_client_id,
        settings.google_client_secret,
        redirect_uri,
        settings.meet_access_type,
    )
    return MeetRoomService(meeting_repository, access, google_rooms, settings.jwt_secret)


def _build_zoom_rooms(
    settings: Settings,
    meeting_repository: MeetingRepository,
    access: AccessService,
) -> MeetRoomService | None:
    if not settings.zoom_client_id:
        return None
    if not settings.zoom_client_secret:
        return None

    redirect_uri = settings.zoom_redirect_uri
    if not redirect_uri:
        redirect_uri = _api_url(settings, "/api/zoom/callback")
    zoom_rooms = ZoomMeetRooms(settings.zoom_client_id, settings.zoom_client_secret, redirect_uri)
    return MeetRoomService(meeting_repository, access, zoom_rooms, settings.jwt_secret)


def _api_url(settings: Settings, path: str) -> str:
    base_url = settings.public_api_url.rstrip('/')
    return f"{base_url}{path}"


def _is_email_code_enabled(settings: Settings, identity: IdentityVerifier | None) -> bool:
    choice = settings.email_code.lower()
    if choice == "on":
        return True
    if choice == "off":
        return False
    return identity is None


def _build_video_rooms(access: AccessService, livekit: LiveKitRooms | None) -> VideoRoomService | None:
    if livekit is None:
        return None
    return VideoRoomService(access, livekit)


def _build_announcer(settings: Settings, shared: SharedState) -> WorkerAnnouncer | None:
    if not settings.worker_address:
        return None
    if shared.redis is None:
        raise ValueError("an API worker needs MEETMIND_REDIS_URL: the state is shared with the main machine there")
    worker = parse_worker(settings.node_id, settings.worker_address)
    return WorkerAnnouncer(shared.workers, worker)


def _build_gateway(settings: Settings, shared: SharedState) -> GatewayWorkers | None:
    if settings.gateway_workers_file is None:
        return None
    return GatewayWorkers(shared.workers, settings.gateway_workers_file)
