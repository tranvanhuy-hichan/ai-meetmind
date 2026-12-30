from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Awaitable, Callable

import httpx

from meetmind.modules.live.models.transcript import MeetingEvent, Segment
from meetmind.integrations.speech.transcription_pool_client import TranscriptionPool, TranscriptionSession

log = logging.getLogger(__name__)

_JOINED = {"joined_not_recording", "joined_recording", "joined_recording_paused"}
_GONE = {"ended", "post_processing", "leaving", "data_deleted"}
_ACTIVE = ("joining", "waiting_room", "joined_not_recording", "joined_recording", "joined_recording_paused")
_MEETING_KEY = "meetmind_meeting_id"    # bot metadata: which of our meetings the bot serves
_OVERLAP = timedelta(seconds=2)         # re-read a little before the last poll so no update falls into a gap
_STREAM_POLL_S = 0.15
_AUDIO_CLOSE_WAIT_S = 5
_WAITING_ROOM_MESSAGE = "Bot đang đứng ở phòng chờ của Meet. Trong cuộc họp, bấm Cho phép (Admit) để bot vào."
_DRAIN_TIMEOUT_MESSAGE = "Whisper chưa xử lý xong audio cuối cuộc họp"


@dataclass
class _Utterance:
    segment_id: str
    speaker: str = ""
    text: str = ""
    start_ms: int = 0
    duration_ms: int = 0
    changed_at: float = 0.0
    final: bool = False
    lang: str = ""


@dataclass
class _Run:
    bot_id: str
    segments: asyncio.Queue = field(default_factory=asyncio.Queue)
    events: asyncio.Queue = field(default_factory=asyncio.Queue)
    poller: asyncio.Task | None = None
    stream: TranscriptionSession | None = None
    cursor: int = 0
    stream_finishing: bool = False
    stream_connected: bool = False


@dataclass
class _Progress:
    utterances: dict[tuple, _Utterance] = field(default_factory=dict)
    first_timestamp_ms: int | None = None
    joined: bool = False
    waiting: bool = False
    updated_after: datetime | None = None
    last_state_check: float = float("-inf")
    draining_since: float | None = None


class AttendeeBot:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        bot_name: str = "MeetMind",
        poll_interval_s: float = 0.5,
        transcription_settings: dict[str, Any] | None = None,
        stable_s: float = 1.5,
        bot_options: dict[str, Any] | None = None,
        state_every_s: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
        client: httpx.AsyncClient | None = None,
        transcript_source: str = "attendee",
        final_segments: bool = False,
        drain_timeout_s: float = 330,
        streaming: bool = False,
        transcription: TranscriptionPool | None = None,
    ):
        if bot_options is None:
            bot_options = {}
        if client is None:
            client = httpx.AsyncClient(
                base_url=base_url.rstrip("/"),
                headers={"Authorization": f"Token {api_key}"},
                timeout=30,
            )
        self._bot_name = bot_name
        self._poll_interval_s = poll_interval_s
        self._transcription = transcription_settings
        self._options = bot_options
        self._stable_s = stable_s
        self._state_every_s = state_every_s
        self._clock = clock
        self._source = transcript_source
        self._final_segments = final_segments
        self._drain_timeout_s = drain_timeout_s
        self._streaming = streaming
        self._pool = transcription
        self._client = client
        self._runs: dict[str, _Run] = {}

    async def join(self, meeting_id: str, meet_url: str) -> None:
        if self._pool is not None and not self._streaming:
            await self._pool.require_local()    # Attendee sends finished recordings to the service of this machine

        body: dict[str, Any] = dict(self._options)
        body["meeting_url"] = meet_url
        body["bot_name"] = self._bot_name
        body["metadata"] = {_MEETING_KEY: meeting_id}
        if self._transcription:
            body["transcription_settings"] = self._transcription

        session = None
        if self._streaming:
            session = await self._open_audio_stream(body)

        try:
            response = await self._client.post("/api/v1/bots", json=body)
            response.raise_for_status()
        except Exception:
            if session is not None:
                await session.http.delete(session.path)
            raise

        bot_id = response.json()["id"]
        run = _Run(bot_id=bot_id, stream=session)
        self._runs[meeting_id] = run
        run.poller = asyncio.create_task(self._poll_loop(meeting_id, run))

    async def leave(self, meeting_id: str) -> None:
        run = self._runs.get(meeting_id)
        if run is None:
            return

        response = await self._client.post(f"/api/v1/bots/{run.bot_id}/leave")
        if response.status_code in (400, 404):
            # The bot never got into the room (blocked, still joining) or is already gone: there is nothing to leave.
            # Report it as a failed join so the meeting returns to a state where the bot can be called again.
            run.events.put_nowait(MeetingEvent("failed", "Đã huỷ kết nối bot"))
            if run.poller is not None:
                run.poller.cancel()
            return
        response.raise_for_status()

    def segments(self, meeting_id: str) -> AsyncIterator[Segment]:
        return self._drain(self._runs[meeting_id].segments)

    def events(self, meeting_id: str) -> AsyncIterator[MeetingEvent]:
        return self._drain(self._runs[meeting_id].events)

    async def release_orphans(self, is_active: Callable[[str], Awaitable[bool]]) -> int:
        own_bot_ids = {run.bot_id for run in self._runs.values()}
        state_filters = [("states", state) for state in _ACTIVE]
        data = await self._get("/api/v1/bots", state_filters)
        if not isinstance(data, dict):
            return 0

        released = 0
        for bot in data.get("results", []):
            metadata = bot.get("metadata") or {}
            meeting_id = metadata.get(_MEETING_KEY)
            if bot.get("id") in own_bot_ids:
                continue
            if meeting_id and await is_active(meeting_id):
                continue
            try:
                response = await self._client.post(f"/api/v1/bots/{bot['id']}/leave")
                response.raise_for_status()
                released += 1
            except httpx.HTTPError:
                log.warning("could not make bot %s leave", bot.get("id"))
        return released

    async def get_recording(self, meeting_id: str) -> str | None:
        return None    # downloading recordings is not implemented yet

    async def _open_audio_stream(self, body: dict[str, Any]) -> TranscriptionSession:
        settings = self._transcription or {}
        openai_settings = settings.get("openai", {})
        language = openai_settings.get("language")

        session = await self._pool.open(language)
        socket_url = session.socket_url(session.server.audio_url)

        websocket_settings = dict(body.get("websocket_settings", {}))
        websocket_settings["per_participant_audio"] = {"url": socket_url, "sample_rate": 16000}
        body["websocket_settings"] = websocket_settings
        return session

    async def _poll_loop(self, meeting_id: str, run: _Run) -> None:
        progress = _Progress()
        try:
            while True:
                now = self._clock()
                if now - progress.last_state_check >= self._state_every_s:
                    progress.last_state_check = now
                    is_over = await self._check_bot_state(meeting_id, run, progress, now)
                    if is_over:
                        break
                await self._read_new_transcript(meeting_id, run, progress, now)
                self._finalize_idle(meeting_id, run, progress, now)

                pause_s = self._poll_interval_s
                if run.stream is not None:
                    pause_s = min(pause_s, _STREAM_POLL_S)
                await asyncio.sleep(pause_s)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("attendee polling failed for %s", meeting_id)
            run.events.put_nowait(MeetingEvent("failed", "Không đọc được transcript từ Attendee; kiểm tra log bot và Whisper."))
        finally:
            run.events.put_nowait(None)
            run.segments.put_nowait(None)
            await self._release_stream(meeting_id, run)

    async def _check_bot_state(self, meeting_id: str, run: _Run, progress: _Progress, now: float) -> bool:
        status = await self._get(f"/api/v1/bots/{run.bot_id}")
        state = status.get("state", "")

        if state == "waiting_room" and not progress.waiting:
            progress.waiting = True
            run.events.put_nowait(MeetingEvent("waiting", _WAITING_ROOM_MESSAGE))
        if state in _JOINED and not progress.joined:
            progress.joined = True
            run.events.put_nowait(MeetingEvent("joined"))

        if state == "fatal_error":
            run.events.put_nowait(MeetingEvent("failed", "Bot gặp lỗi"))
            return True
        if state not in _GONE or not progress.joined:
            return False

        if run.stream is not None:
            return await self._finish_stream(meeting_id, run, progress, state, now)

        # Audio transcription tasks can still be running after the bot leaves.
        # Wait for them before drafting minutes, instead of losing the last utterance.
        if self._final_segments and status.get("transcription_state") not in {"complete", "failed"}:
            if progress.draining_since is None:
                progress.draining_since = now
            self._check_drain_timeout(progress, now)
            return False

        await self._emit_new(meeting_id, run, progress, now, None)
        self._finish_all(meeting_id, run, progress)
        if self._final_segments and status.get("transcription_state") == "failed":
            run.events.put_nowait(MeetingEvent("failed", "Phiên âm audio thất bại; kiểm tra log Attendee và Whisper."))
        else:
            run.events.put_nowait(MeetingEvent("ended"))
        return True

    async def _finish_stream(self, meeting_id: str, run: _Run, progress: _Progress, state: str, now: float) -> bool:
        complete = await self._read_stream(meeting_id, run)
        if complete:
            run.events.put_nowait(MeetingEvent("ended"))
            return True

        if progress.draining_since is None and state != "leaving":
            progress.draining_since = now

        # Let Attendee close its audio sender and drain the final frames first.
        waited_long_enough = progress.draining_since is not None and now - progress.draining_since >= _AUDIO_CLOSE_WAIT_S
        can_finish = not run.stream_connected or state in {"ended", "data_deleted"} or waited_long_enough
        if state != "leaving" and not run.stream_finishing and can_finish:
            response = await run.stream.http.post(f"{run.stream.path}/finish")
            response.raise_for_status()
            run.stream_finishing = True

        self._check_drain_timeout(progress, now)
        return False

    def _check_drain_timeout(self, progress: _Progress, now: float) -> None:
        if progress.draining_since is None:
            return
        if now - progress.draining_since > self._drain_timeout_s:
            raise TimeoutError(_DRAIN_TIMEOUT_MESSAGE)

    async def _read_new_transcript(self, meeting_id: str, run: _Run, progress: _Progress, now: float) -> None:
        polled_at = datetime.now(timezone.utc)
        if run.stream is not None:
            await self._read_stream(meeting_id, run)
        else:
            await self._emit_new(meeting_id, run, progress, now, progress.updated_after)
        progress.updated_after = polled_at - _OVERLAP

    async def _read_stream(self, meeting_id: str, run: _Run) -> bool:
        response = await run.stream.http.get(run.stream.path, params={"after": run.cursor})
        response.raise_for_status()
        body = response.json()
        if body.get("error"):
            raise RuntimeError(body["error"])

        for event in body["events"]:
            values = dict(event["segment"])
            values["meeting_id"] = meeting_id
            run.segments.put_nowait(Segment(**values))

        run.cursor = body["cursor"]
        run.stream_connected = bool(body.get("connected"))
        return bool(body["finished"])

    async def _emit_new(
        self, meeting_id: str, run: _Run, progress: _Progress, now: float, since: datetime | None
    ) -> None:
        params = None
        if since is not None:
            params = {"updated_after": since.isoformat()}

        try:
            items = await self._get(f"/api/v1/bots/{run.bot_id}/transcript", params)
        except httpx.HTTPStatusError:
            return    # no transcript yet

        if not isinstance(items, list):
            return
        for item in items:
            self._record_utterance(meeting_id, run, progress, item, now)

    def _record_utterance(self, meeting_id: str, run: _Run, progress: _Progress, item: dict, now: float) -> None:
        transcription = item.get("transcription") or {}
        text = (transcription.get("transcript") or "").strip()
        if not text:
            return

        timestamp_ms = int(item.get("timestamp_ms") or 0)
        if progress.first_timestamp_ms is None:
            # epoch timestamps -> relative to the first utterance
            if timestamp_ms > 10**11:
                progress.first_timestamp_ms = timestamp_ms
            else:
                progress.first_timestamp_ms = 0

        speaker_key = item.get("speaker_uuid") or item.get("speaker_name")
        key = (speaker_key, item.get("timestamp_ms"))
        utterance = progress.utterances.get(key)
        if utterance is None:
            segment_id = f"seg_{run.bot_id}_{len(progress.utterances) + 1}"
            utterance = _Utterance(segment_id=segment_id)
            progress.utterances[key] = utterance

        utterance.speaker = item.get("speaker_name") or "Người nói"
        utterance.lang = transcription.get("language") or ""
        utterance.start_ms = max(timestamp_ms - progress.first_timestamp_ms, 0)
        utterance.duration_ms = int(item.get("duration_ms") or 0)

        if text != utterance.text:
            utterance.text = text
            utterance.changed_at = now
            utterance.final = self._final_segments
            self._emit(meeting_id, run, utterance, final=self._final_segments)

    def _emit(self, meeting_id: str, run: _Run, utterance: _Utterance, final: bool) -> None:
        segment = Segment(
            id=utterance.segment_id,
            meeting_id=meeting_id,
            speaker=utterance.speaker,
            start_ms=utterance.start_ms,
            end_ms=utterance.start_ms + utterance.duration_ms,
            text=utterance.text,
            lang=utterance.lang,
            is_final=final,
            source=self._source,
        )
        run.segments.put_nowait(segment)

    def _finish_all(self, meeting_id: str, run: _Run, progress: _Progress) -> None:
        for utterance in progress.utterances.values():
            if not utterance.final and utterance.text:
                utterance.final = True
                self._emit(meeting_id, run, utterance, final=True)

    def _finalize_idle(self, meeting_id: str, run: _Run, progress: _Progress, now: float) -> None:
        for utterance in progress.utterances.values():
            if not utterance.final and utterance.text and now - utterance.changed_at >= self._stable_s:
                utterance.final = True
                self._emit(meeting_id, run, utterance, final=True)

    async def _release_stream(self, meeting_id: str, run: _Run) -> None:
        if run.stream is None:
            return
        try:
            await run.stream.http.delete(run.stream.path)
        except httpx.HTTPError:
            log.warning("could not release Whisper session for %s", meeting_id)

    async def _get(self, path: str, params: dict | list | None = None) -> Any:
        response = await self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    @staticmethod
    async def _drain(queue: asyncio.Queue):
        while True:
            item = await queue.get()
            if item is None:
                return
            yield item
