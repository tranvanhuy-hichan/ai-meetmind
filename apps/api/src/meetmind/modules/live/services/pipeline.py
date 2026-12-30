from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

from meetmind.modules.live.schemas.transcript import segment_view
from meetmind.common.errors import Invalid
from meetmind.common.languages import guess_lang
from meetmind.common.ports import EventBus
from meetmind.common.topics import PIPELINE_COMMANDS, meeting_topic
from meetmind.modules.live.ports.live import MeetingBot
from meetmind.modules.live.repositories.transcript import TranscriptRepository
from meetmind.modules.live.models.transcript import MeetingEvent, Segment
from meetmind.modules.live.services.translation import TranslationService
from meetmind.modules.meeting.models.meeting import MeetingStatus
from meetmind.modules.meeting.ports.meeting import MeetingLeases
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.room.services.presence import PresenceRegistry

log = logging.getLogger(__name__)

RENEW_EVERY_S = 10    # a lease lasts 30 seconds, so two renewals may fail before it is lost

FinalizeHook = Callable[[str], Awaitable[None]]


class LivePipeline:
    def __init__(
        self,
        bot: MeetingBot,
        meeting_repository: MeetingRepository, transcript_repository: TranscriptRepository,
        bus: EventBus,
        presence: PresenceRegistry,
        translation: TranslationService,
        leases: MeetingLeases,
        on_ended: FinalizeHook | None = None,
        context_size: int = 4,
        recordings_dir: Path | None = None,
        on_recorded: Callable[[str], Awaitable[None]] | None = None,
    ):
        self._bot = bot
        self._meeting_repository = meeting_repository
        self._transcript_repository = transcript_repository
        self._bus = bus
        self._presence = presence
        self._translation = translation
        self._leases = leases
        self._on_ended = on_ended
        self._context_size = context_size
        self._recordings_dir = recordings_dir
        self._on_recorded = on_recorded
        self._runs: dict[str, tuple[asyncio.Task, asyncio.Task]] = {}
        self._context: dict[str, deque[Segment]] = {}
        self._background: set[asyncio.Task] = set()

    def open(self) -> None:
        self._spawn(self._listen_for_commands())
        self._spawn(self._keep_leases())

    def is_running(self, meeting_id: str) -> bool:
        return meeting_id in self._runs

    async def start(self, meeting_id: str, meet_url: str) -> None:
        is_acquired = await self._leases.acquire(meeting_id)
        if not is_acquired:
            raise Invalid("Bot đã được gọi vào cuộc họp này")
        await self._call_bot(meeting_id, meet_url)

        self._context[meeting_id] = deque(maxlen=self._context_size + 1)
        segment_task = asyncio.create_task(self._consume_segments(meeting_id))
        event_task = asyncio.create_task(self._consume_events(meeting_id, segment_task))
        self._runs[meeting_id] = (segment_task, event_task)

    async def stop(self, meeting_id: str) -> None:
        if self.is_running(meeting_id):
            await self._bot.leave(meeting_id)
            return
        command = {"type": "stop", "meeting_id": meeting_id}
        await self._send_to_owner(meeting_id, command)

    async def start_recording(self, meeting_id: str, recording_id: str) -> None:
        await self._record(meeting_id, recording_id)

    async def stop_recording(self, meeting_id: str) -> None:
        await self._record(meeting_id, None)

    async def shutdown(self) -> None:
        tasks = []
        for segment_task, event_task in self._runs.values():
            tasks.append(segment_task)
            tasks.append(event_task)
        tasks.extend(self._background)

        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)    # each event task gives its lease back on the way out
        self._runs.clear()

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _listen_for_commands(self) -> None:
        commands = self._bus.subscribe(PIPELINE_COMMANDS)
        while True:
            command = await commands.get()
            meeting_id = command.get("meeting_id", "")
            if not self.is_running(meeting_id):
                continue
            try:
                await self._run_command(meeting_id, command)
            except Exception:
                log.exception("could not %s %s for another process", command.get("type"), meeting_id)

    async def _run_command(self, meeting_id: str, command: dict) -> None:
        if command.get("type") == "stop":
            await self._bot.leave(meeting_id)
        elif command.get("type") == "record":
            await self._record(meeting_id, command.get("recording_id"))

    async def _record(self, meeting_id: str, recording_id: str | None) -> None:
        if not self.is_running(meeting_id):
            command = {"type": "record", "meeting_id": meeting_id, "recording_id": recording_id}
            await self._send_to_owner(meeting_id, command)
            return
        if recording_id is None:
            await self._bot.stop_recording(meeting_id)
            return
        path = self._recordings_dir / f"{recording_id}.pcm"
        await self._bot.start_recording(meeting_id, str(path))

    async def _send_to_owner(self, meeting_id: str, command: dict) -> None:
        is_held = await self._leases.is_held(meeting_id)
        if not is_held:
            raise Invalid("Bot chưa ở trong cuộc họp")
        await self._bus.publish(PIPELINE_COMMANDS, command)

    async def _keep_leases(self) -> None:
        while True:
            await asyncio.sleep(RENEW_EVERY_S)
            meeting_ids = list(self._runs)
            for meeting_id in meeting_ids:
                await self._renew_lease(meeting_id)

    async def _renew_lease(self, meeting_id: str) -> None:
        try:
            still_ours = await self._leases.renew(meeting_id)
        except Exception:
            log.warning("could not renew the lease of %s, trying again", meeting_id)
            return
        if not still_ours:
            self._abandon(meeting_id)

    def _abandon(self, meeting_id: str) -> None:
        run = self._runs.pop(meeting_id, None)
        if run is None:
            return
        log.error("lost the lease of %s, dropping its transcript stream", meeting_id)
        for task in run:
            task.cancel()

    async def _call_bot(self, meeting_id: str, meet_url: str) -> None:
        try:
            await self._set_status(meeting_id, MeetingStatus.BOT_JOINING)
            await self._bot.join(meeting_id, meet_url)
        except Exception as error:
            await self._set_status(meeting_id, MeetingStatus.BOT_FAILED)
            await self._leases.release(meeting_id)
            raise Invalid(f"Không thể gọi bot vào cuộc họp: {error}") from error

    async def _set_status(self, meeting_id: str, status: MeetingStatus) -> None:
        await self._meeting_repository.set_status(meeting_id, status.value)
        payload = {"type": "status", "status": status.value}
        await self._publish(meeting_id, payload)

    async def _publish(self, meeting_id: str, payload: dict) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, payload)

    async def _consume_segments(self, meeting_id: str) -> None:
        try:
            async for segment in self._bot.segments(meeting_id):
                await self._on_segment(meeting_id, segment)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("segment stream failed for %s", meeting_id)

    async def _on_segment(self, meeting_id: str, segment: Segment) -> None:
        if not segment.lang:
            language = guess_lang(segment.text)
            segment = replace(segment, lang=language)
        has_text = bool(segment.text.strip())

        if segment.is_final:
            event_type = "segment.final"
        else:
            event_type = "segment.partial"

        if segment.is_final and has_text:
            await self._transcript_repository.add_segment(segment)
        payload = {"type": event_type, "segment": segment_view(segment)}
        await self._publish(meeting_id, payload)
        if has_text:
            await self._translate(meeting_id, segment)

    async def _translate(self, meeting_id: str, segment: Segment) -> None:
        recent_segments = list(self._context.get(meeting_id, []))
        context = recent_segments[-self._context_size :]
        if segment.is_final:
            self._remember_for_context(meeting_id, segment)

        viewer_languages = await self._presence.languages(meeting_id)
        target_languages = viewer_languages - {segment.lang}
        for language in target_languages:
            if segment.is_final:
                self._spawn(self._translation.translate_and_publish(segment, language, context))
            else:
                # live, while the person is still speaking
                self._spawn(self._translation.translate_partial(segment, language, context))

    def _remember_for_context(self, meeting_id: str, segment: Segment) -> None:
        empty_history = deque(maxlen=self._context_size + 1)
        history = self._context.setdefault(meeting_id, empty_history)
        history.append(segment)

    async def _consume_events(self, meeting_id: str, segment_task: asyncio.Task) -> None:
        try:
            async for event in self._bot.events(meeting_id):
                is_finished = await self._on_event(meeting_id, event, segment_task)
                if is_finished:
                    break
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("event stream failed for %s", meeting_id)
        finally:
            self._runs.pop(meeting_id, None)
            self._context.pop(meeting_id, None)
            await self._leases.release(meeting_id)

    async def _on_event(self, meeting_id: str, event: MeetingEvent, segment_task: asyncio.Task) -> bool:
        if event.type == "joined":
            await self._on_joined(meeting_id)
        elif event.type == "waiting":
            payload = {"type": "bot.waiting", "detail": event.detail}
            await self._publish(meeting_id, payload)
        elif event.type == "recorded":
            if self._on_recorded:
                self._spawn(self._on_recorded(event.detail))
        elif event.type == "failed":
            await self._set_status(meeting_id, MeetingStatus.BOT_FAILED)
            return True
        elif event.type == "ended":
            await self._on_meeting_ended(meeting_id, segment_task)
            return True
        return False

    async def _on_joined(self, meeting_id: str) -> None:
        now = datetime.now(timezone.utc)
        await self._meeting_repository.set_started_at(meeting_id, now)
        await self._set_status(meeting_id, MeetingStatus.LIVE)

    async def _on_meeting_ended(self, meeting_id: str, segment_task: asyncio.Task) -> None:
        await asyncio.wait({segment_task}, timeout=30)    # let the last segments drain
        now = datetime.now(timezone.utc)
        await self._meeting_repository.set_ended_at(meeting_id, now)
        await self._set_status(meeting_id, MeetingStatus.ENDED)
        if self._on_ended:
            self._spawn(self._on_ended(meeting_id))
