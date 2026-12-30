from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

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

RENEW_EVERY_S = 10  # a lease lasts 30 seconds, so two renewals may fail before it is lost

FinalizeHook = Callable[[str], Awaitable[None]]


class LivePipeline:
    """bot -> segments -> store -> broadcast -> translate for whoever is reading another language.

    One API process listens to the bot of a meeting and holds its lease. A request to stop may reach any process;
    it is passed on to the owner over the event bus."""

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
        """Starts the housekeeping of this process; call once when the application starts."""
        self._spawn(self._listen_for_commands())
        self._spawn(self._keep_leases())

    def is_running(self, meeting_id: str) -> bool:
        return meeting_id in self._runs

    async def start(self, meeting_id: str, meet_url: str) -> None:
        if not await self._leases.acquire(meeting_id):
            raise Invalid("Bot đã được gọi vào cuộc họp này")
        try:
            await self._set_status(meeting_id, MeetingStatus.BOT_JOINING)
            await self._bot.join(meeting_id, meet_url)
        except Exception as exc:
            await self._set_status(meeting_id, MeetingStatus.BOT_FAILED)
            await self._leases.release(meeting_id)
            raise Invalid(f"Không thể gọi bot vào cuộc họp: {exc}") from exc
        self._context[meeting_id] = deque(maxlen=self._context_size + 1)
        seg_task = asyncio.create_task(self._consume_segments(meeting_id))
        evt_task = asyncio.create_task(self._consume_events(meeting_id, seg_task))
        self._runs[meeting_id] = (seg_task, evt_task)

    async def stop(self, meeting_id: str) -> None:
        if self.is_running(meeting_id):
            await self._bot.leave(meeting_id)
            return
        if not await self._leases.is_held(meeting_id):
            raise Invalid("Bot chưa ở trong cuộc họp")
        await self._bus.publish(PIPELINE_COMMANDS, {"type": "stop", "meeting_id": meeting_id})

    async def start_recording(self, meeting_id: str, recording_id: str) -> None:
        await self._record(meeting_id, recording_id)

    async def stop_recording(self, meeting_id: str) -> None:
        await self._record(meeting_id, None)

    async def _record(self, meeting_id: str, recording_id: str | None) -> None:
        """Starts writing the sound down under `recording_id`, or stops when it is None."""
        if not self.is_running(meeting_id):
            if not await self._leases.is_held(meeting_id):
                raise Invalid("Bot chưa ở trong cuộc họp")
            await self._bus.publish(PIPELINE_COMMANDS, {"type": "record", "meeting_id": meeting_id, "recording_id": recording_id})
        elif recording_id is None:
            await self._bot.stop_recording(meeting_id)
        else:
            await self._bot.start_recording(meeting_id, str(self._recordings_dir / f"{recording_id}.pcm"))

    async def shutdown(self) -> None:
        tasks = [task for run in self._runs.values() for task in run]
        tasks.extend(self._background)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)  # each event task gives its lease back on the way out
        self._runs.clear()

    async def _listen_for_commands(self) -> None:
        commands = self._bus.subscribe(PIPELINE_COMMANDS)
        while True:
            command = await commands.get()
            meeting_id = command.get("meeting_id", "")
            if not self.is_running(meeting_id):
                continue
            try:
                if command.get("type") == "stop":
                    await self._bot.leave(meeting_id)
                elif command.get("type") == "record":
                    await self._record(meeting_id, command.get("recording_id"))
            except Exception:
                log.exception("could not %s %s for another process", command.get("type"), meeting_id)

    async def _keep_leases(self) -> None:
        while True:
            await asyncio.sleep(RENEW_EVERY_S)
            for meeting_id in list(self._runs):
                try:
                    still_ours = await self._leases.renew(meeting_id)
                except Exception:
                    log.warning("could not renew the lease of %s, trying again", meeting_id)
                    continue
                if not still_ours:
                    self._abandon(meeting_id)

    def _abandon(self, meeting_id: str) -> None:
        """This process was cut off for so long that another one took the meeting over."""
        run = self._runs.pop(meeting_id, None)
        if run is None:
            return
        log.error("lost the lease of %s, dropping its transcript stream", meeting_id)
        for task in run:
            task.cancel()

    async def _consume_segments(self, meeting_id: str) -> None:
        try:
            async for seg in self._bot.segments(meeting_id):
                await self._on_segment(meeting_id, seg)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("segment stream failed for %s", meeting_id)

    async def _consume_events(self, meeting_id: str, seg_task: asyncio.Task) -> None:
        try:
            async for event in self._bot.events(meeting_id):
                if await self._on_event(meeting_id, event, seg_task):
                    break
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("event stream failed for %s", meeting_id)
        finally:
            self._runs.pop(meeting_id, None)
            self._context.pop(meeting_id, None)
            await self._leases.release(meeting_id)

    async def _on_event(self, meeting_id: str, event: MeetingEvent, seg_task: asyncio.Task) -> bool:
        """Returns True when the meeting is over and the event loop should stop."""
        if event.type == "joined":
            await self._meeting_repository.update_meeting(meeting_id, started_at=datetime.now(timezone.utc))
            await self._set_status(meeting_id, MeetingStatus.LIVE)
        elif event.type == "waiting":
            await self._publish(meeting_id, {"type": "bot.waiting", "detail": event.detail})
        elif event.type == "recorded":
            if self._on_recorded:
                self._spawn(self._on_recorded(event.detail))
        elif event.type == "failed":
            await self._set_status(meeting_id, MeetingStatus.BOT_FAILED)
            return True
        elif event.type == "ended":
            await asyncio.wait({seg_task}, timeout=30)  # let the last segments drain
            await self._meeting_repository.update_meeting(meeting_id, ended_at=datetime.now(timezone.utc))
            await self._set_status(meeting_id, MeetingStatus.ENDED)
            if self._on_ended:
                self._spawn(self._on_ended(meeting_id))
            return True
        return False

    async def _on_segment(self, meeting_id: str, seg: Segment) -> None:
        if not seg.lang:
            seg = replace(seg, lang=guess_lang(seg.text))
        kind = "segment.final" if seg.is_final else "segment.partial"
        if seg.is_final and seg.text.strip():
            await self._transcript_repository.add_segment(seg)
        await self._publish(meeting_id, {"type": kind, "segment": asdict(seg)})
        if not seg.text.strip():
            return
        context = list(self._context.get(meeting_id, []))[-self._context_size :]
        if not seg.is_final:
            for lang in await self._presence.languages(meeting_id) - {seg.lang}:
                self._spawn(self._translation.translate_partial(seg, lang, context))  # live, while the person is still speaking
            return
        self._context.setdefault(meeting_id, deque(maxlen=self._context_size + 1)).append(seg)
        for lang in await self._presence.languages(meeting_id) - {seg.lang}:
            self._spawn(self._translation.translate_and_publish(seg, lang, context))

    async def _set_status(self, meeting_id: str, status: MeetingStatus) -> None:
        await self._meeting_repository.update_meeting(meeting_id, status=status.value)
        await self._publish(meeting_id, {"type": "status", "status": status.value})

    async def _publish(self, meeting_id: str, payload: dict) -> None:
        await self._bus.publish(meeting_topic(meeting_id), payload)

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
