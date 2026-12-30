from __future__ import annotations

import logging
from dataclasses import replace

from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.live.ports.live import ASR, MeetingBot
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.meeting.models.meeting import MeetingStatus
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.minutes.services.minutes import MinutesService

log = logging.getLogger(__name__)


class PostMeetingService:
    def __init__(
        self,
        meeting_repository: MeetingRepository,
        transcript_repository: TranscriptRepository,
        bot: MeetingBot,
        asr: ASR | None,
        minutes: MinutesService,
        bus: EventBus,
        auto_minutes: bool = True,
    ):
        self._meeting_repository = meeting_repository
        self._transcript_repository = transcript_repository
        self._bot = bot
        self._asr = asr
        self._minutes = minutes
        self._bus = bus
        self._auto_minutes = auto_minutes

    async def finalize(self, meeting_id: str) -> None:
        await self._set_status(meeting_id, MeetingStatus.PROCESSING)
        try:
            await self._ensure_transcript(meeting_id)
            if self._auto_minutes:
                await self._minutes.generate(meeting_id)
                await self._notify_room(meeting_id, {"type": "minutes.ready"})
        except Exception:
            log.exception("post-meeting processing failed for %s", meeting_id)
        await self._set_status(meeting_id, MeetingStatus.READY)

    async def _ensure_transcript(self, meeting_id: str) -> None:
        segments = await self._transcript_repository.list_segments(meeting_id)
        if segments or self._asr is None:
            return

        recording_path = await self._bot.get_recording(meeting_id)
        if not recording_path:
            return

        transcribed_segments = await self._asr.transcribe_file(recording_path)
        for segment in transcribed_segments:
            meeting_segment = replace(segment, meeting_id=meeting_id)
            await self._transcript_repository.add_segment(meeting_segment)

    async def _set_status(self, meeting_id: str, status: MeetingStatus) -> None:
        await self._meeting_repository.set_status(meeting_id, status.value)
        await self._notify_room(meeting_id, {"type": "status", "status": status.value})

    async def _notify_room(self, meeting_id: str, event: dict) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, event)
