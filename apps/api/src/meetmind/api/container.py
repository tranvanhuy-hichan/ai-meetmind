"""Composition root: the only place that knows which adapter implements which port."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from meetmind.api.adapters import build_asr, build_bot, build_embedder, build_llm, build_mailer, build_store, build_transcription, build_translator, transcription_key
from meetmind.api.settings import Settings
from meetmind.api.shared_state import SharedState, build_shared_state
from meetmind.app.database import Database
from meetmind.common.ports import EmailSender, EventBus, ObjectStore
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
from meetmind.modules.auth.auth_ports import IdentityVerifier, UserRepository
from meetmind.modules.auth.auth_service import AuthService
from meetmind.modules.auth.user_repository import SqlUserRepository
from meetmind.modules.chat.chat_repository import SqlChatRepository
from meetmind.modules.chat.chat_service import ChatService
from meetmind.modules.document.document_ports import DocumentRepository
from meetmind.modules.document.document_repository import SqlDocumentRepository
from meetmind.modules.document.document_service import DocumentService
from meetmind.modules.guest.guest_repository import SqlGuestRepository
from meetmind.modules.guest.guest_service import GuestService
from meetmind.modules.live.live_pipeline_service import LivePipeline
from meetmind.modules.live.live_ports import TranscriptRepository
from meetmind.modules.live.transcript_repository import SqlTranscriptRepository
from meetmind.modules.live.translation_service import TranslationService
from meetmind.modules.live.worker_model import parse_worker
from meetmind.modules.live.worker_service import WorkerAnnouncer
from meetmind.modules.meeting.access_service import AccessService
from meetmind.modules.meeting.directory_service import MeetingDirectory
from meetmind.modules.meeting.hand_service import HandService
from meetmind.modules.meeting.meet_room_service import MeetRoomService
from meetmind.modules.meeting.meeting_index_repository import SqlMeetingIndex
from meetmind.modules.meeting.meeting_ports import MeetingRepository
from meetmind.modules.meeting.meeting_repository import SqlMeetingRepository
from meetmind.modules.meeting.meeting_service import MeetingService
from meetmind.modules.meeting.presence_service import PresenceRegistry
from meetmind.modules.meeting.presenter_service import PresenterService
from meetmind.modules.meeting.recovery_service import RecoveryService
from meetmind.modules.meeting.reminder_service import ReminderService
from meetmind.modules.meeting.video_room_service import VideoRoomService
from meetmind.modules.minutes.minutes_ports import MinutesExporter, MinutesRepository
from meetmind.modules.minutes.minutes_repository import SqlMinutesRepository
from meetmind.modules.minutes.minutes_service import MinutesService
from meetmind.modules.minutes.post_meeting_service import PostMeetingService
from meetmind.modules.organization.invitation_service import InvitationService
from meetmind.modules.organization.organization_ports import OrganizationRepository
from meetmind.modules.organization.organization_repository import SqlOrganizationRepository
from meetmind.modules.organization.organization_service import OrgService
from meetmind.modules.poll.poll_repository import SqlPollRepository
from meetmind.modules.poll.poll_service import PollService
from meetmind.modules.question.question_repository import SqlVectorRepository
from meetmind.modules.question.question_service import QuestionService
from meetmind.modules.recording.recording_repository import SqlRecordingRepository
from meetmind.modules.recording.recording_service import RecordingArchive, RecordingControl
from meetmind.modules.task.task_repository import SqlTaskRepository
from meetmind.modules.task.task_service import TaskService

log = logging.getLogger(__name__)

_TRACKING_LEASE = "older-minutes"  # leases are named by meeting id; this name cannot be one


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
        """With the console mailer nothing is delivered, so the sign-in code is shown on screen instead."""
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
            return  # another process is doing it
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


def _livekit_rooms(settings: Settings) -> LiveKitRooms | None:
    if not (settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret):
        return None
    return LiveKitRooms(settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret)


def _announcer(settings: Settings, shared: SharedState) -> WorkerAnnouncer | None:
    if not settings.worker_address:
        return None
    if shared.redis is None:
        raise ValueError("an API worker needs MEETMIND_REDIS_URL: the state is shared with the main machine there")
    return WorkerAnnouncer(shared.workers, parse_worker(settings.node_id, settings.worker_address))


def _gateway(settings: Settings, shared: SharedState) -> GatewayWorkers | None:
    if settings.gateway_workers_file is None:
        return None
    return GatewayWorkers(shared.workers, settings.gateway_workers_file)


def build_container(settings: Settings, config: dict[str, Any]) -> Container:
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    prompts = PromptLibrary(settings.prompts_dir)

    database = Database(settings.database_url)
    user_repository = SqlUserRepository(database.session)
    organization_repository = SqlOrganizationRepository(database.session)
    meeting_repository = SqlMeetingRepository(database.session)
    document_repository = SqlDocumentRepository(database.session)
    transcript_repository = SqlTranscriptRepository(database.session)
    minutes_repository = SqlMinutesRepository(database.session)
    shared = build_shared_state(settings)
    bus = shared.bus
    presence = PresenceRegistry(shared.presence)
    access = AccessService(meeting_repository)

    livekit = _livekit_rooms(settings)
    transcription = build_transcription(config["bot"], shared.workers)

    async def is_same_room(meeting_id: str) -> bool:
        meeting = await repo.get_meeting(meeting_id)
        return meeting is not None and meeting.same_room

    bot = build_bot(config["bot"], livekit, transcription, is_same_room)
    realtime_llm = build_llm(config["llm"], prompts, "realtime_model")
    report_llm = build_llm(config["llm"], prompts, "report_model")

    translator_cfg = config["translator"]
    translation = TranslationService(
        build_translator(translator_cfg, realtime_llm),
        transcript_repository,
        bus,
        partials=bool(translator_cfg.get("partial", translator_cfg.get("adapter", "demo") != "demo")),
    )
    task_store = SqlTaskRepository(database.session)
    minutes = MinutesService(meeting_repository, transcript_repository, minutes_repository, report_llm, task_store, output_lang=config["minutes"].get("output_lang", "Vietnamese"))
    post_meeting = PostMeetingService(
        meeting_repository, transcript_repository, bot, build_asr(config["asr"]), minutes, bus, auto_minutes=bool(config["minutes"].get("auto", True))
    )
    store = build_store(config["storage"], data_dir)
    recording_store = SqlRecordingRepository(database.session)
    recordings = RecordingArchive(recording_store, access, store, FfmpegEncoder(), bus)
    recordings_dir = data_dir / "recordings"
    pipeline = LivePipeline(
        bot, meeting_repository, transcript_repository, bus, presence, translation, shared.leases,
        on_ended=post_meeting.finalize, recordings_dir=recordings_dir, on_recorded=recordings.save,
    )
    recovery = RecoveryService(meeting_repository, shared.leases, post_meeting.finalize, bot.release_orphans)

    mailer = build_mailer(config["email"])
    invitations = InvitationService(organization_repository, meeting_repository, mailer)
    identity = (
        GoogleIdentityVerifier(settings.google_client_id, settings.google_allowed_domains) if settings.google_client_id else None
    )
    meet_rooms = (
        MeetRoomService(
            meeting_repository,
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
            meeting_repository,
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
        recorder=RecordingControl(recording_store, access, pipeline, bus),
        recordings_dir=recordings_dir,
        mailer=mailer,
        auth=AuthService(user_repository, organization_repository, mailer, invitations, email_code_enabled=email_code),
        identity=identity,
        meet_rooms=meet_rooms,
        zoom_rooms=zoom_rooms,
        video_rooms=VideoRoomService(access, livekit) if livekit else None,
        orgs=OrgService(organization_repository, invitations, settings.app_url),
        directory=MeetingDirectory(SqlMeetingIndex(database.session), organization_repository, minutes_repository, presence),
        meetings=MeetingService(organization_repository, meeting_repository, access, pipeline, bus, invitations, settings.app_url),
        documents=DocumentService(
            document_repository,
            store,
            LibreOfficeProcessor(),
            access,
            bus,
            max_bytes=settings.max_upload_mb * 1024 * 1024,
        ),
        presenter=PresenterService(meeting_repository, document_repository, bus, shared.presenters, presence),
        hands=HandService(bus, shared.hands, presence),
        guests=GuestService(user_repository, meeting_repository, access, SqlGuestRepository(database.session), bus),
        chat=ChatService(SqlChatRepository(database.session), access, bus),
        questions=QuestionService(transcript_repository, minutes_repository, access, report_llm, build_embedder(config["llm"]), SqlVectorRepository(database.session)),
        polls=PollService(SqlPollRepository(database.session), access, bus),
        minutes=minutes,
        tasks=TaskService(task_store, access),
        reminders=ReminderService(organization_repository, meeting_repository, task_store, mailer, settings.app_url),
        exporters={"docx": DocxExporter(), "md": MarkdownExporter()},
        finalize=post_meeting.finalize,
        recovery=recovery,
        transcription=transcription,
        transcription_key=transcription_key(config["bot"]),
        announcer=_announcer(settings, shared),
        gateway=_gateway(settings, shared),
    )
