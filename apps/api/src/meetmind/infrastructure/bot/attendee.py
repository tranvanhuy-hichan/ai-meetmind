"""Adapter for the Attendee meeting-bot API (https://github.com/attendee-labs/attendee).

Checked against Attendee's source code (routes, `Authorization: Token <key>`, bot states, the transcript
serializer, the `updated_after` filter and how caption utterances are saved), and exercised in a real Google Meet.

How it works: create a bot for the meeting URL, then poll the bot's transcript several times a second.
Caption mode reads platform captions; Whisper mode asks Attendee to transcribe per-speaker audio via our local service.
Anything under `transcription_settings` in the config is passed on as is, and `bot_options` is merged into the
request as well (for example `zoom_settings`).

Caption streaming: Attendee rewrites a caption utterance in place while the person is still speaking (it uses
update_or_create), so the same utterance is read many times with growing text. Every change is emitted at once as a
partial segment (same id), and the segment becomes final when its text has not changed for `stable_s` seconds
(or when the meeting ends). Only utterances changed since the previous poll are requested (`updated_after`).
Whisper audio chunks are already final: emit once and wait for pending transcription tasks at meeting end.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncIterator, Awaitable, Callable
from urllib.parse import quote

import httpx

from meetmind.domain.models import MeetingEvent, Segment

log = logging.getLogger(__name__)

_JOINED = {"joined_not_recording", "joined_recording", "joined_recording_paused"}
_GONE = {"ended", "post_processing", "leaving", "data_deleted"}
_ACTIVE = ("joining", "waiting_room", "joined_not_recording", "joined_recording", "joined_recording_paused")
_MEETING_KEY = "meetmind_meeting_id"  # bot metadata: which of our meetings the bot serves
_OVERLAP = timedelta(seconds=2)  # re-read a little before the last poll so no update falls into a gap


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
    stream_id: str | None = None
    cursor: int = 0
    stream_finishing: bool = False
    stream_connected: bool = False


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
        whisper_health_url: str | None = None,
        drain_timeout_s: float = 330,
        streaming: bool = False,
        whisper_api_key: str = "",
        whisper_ws_base_url: str = "ws://host.docker.internal:8178",
        whisper_client: httpx.AsyncClient | None = None,
    ):
        self._bot_name = bot_name
        self._poll = poll_interval_s
        self._transcription = transcription_settings
        self._options = bot_options or {}
        self._stable = stable_s
        self._state_every = state_every_s
        self._clock = clock
        self._source = transcript_source
        self._final_segments = final_segments
        self._whisper_health_url = whisper_health_url
        self._drain_timeout = drain_timeout_s
        self._streaming = streaming
        self._whisper_key = whisper_api_key
        self._whisper_ws = whisper_ws_base_url.rstrip('/')
        self._whisper = whisper_client or httpx.AsyncClient(
            base_url=(whisper_health_url or 'http://localhost:8178/health').removesuffix('/health'),
            headers={'Authorization': f'Bearer {whisper_api_key}'}, timeout=60,
        )
        self._client = client or httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Token {api_key}"},
            timeout=30,
        )
        self._runs: dict[str, _Run] = {}

    async def join(self, meeting_id: str, meet_url: str) -> None:
        if self._whisper_health_url:
            async with httpx.AsyncClient(timeout=5) as health_client:
                try:
                    response = await health_client.get(self._whisper_health_url)
                    response.raise_for_status()
                    health = response.json()
                    if health.get("engine") != "faster-whisper" or (self._streaming and not health.get('streaming')):
                        raise ValueError("Unexpected Whisper service")
                except Exception as exc:
                    raise RuntimeError("Whisper chưa sẵn sàng. Chạy make whisper-start hoặc make whisper-local trước.") from exc
        body: dict[str, Any] = {
            **self._options,
            "meeting_url": meet_url,
            "bot_name": self._bot_name,
            "metadata": {_MEETING_KEY: meeting_id},
        }
        if self._transcription:
            body["transcription_settings"] = self._transcription
        session = None
        if self._streaming:
            if not self._whisper_key:
                raise RuntimeError('Thiếu WHISPER_API_KEY. Chạy make whisper-setup và khởi động lại backend.')
            language = (self._transcription or {}).get('openai', {}).get('language')
            response = await self._whisper.post('/v1/realtime/sessions', json={'language': language})
            response.raise_for_status()
            session = response.json()
            socket = f"{self._whisper_ws}/v1/realtime/audio/{session['id']}?token={quote(session['token'], safe='')}"
            body['websocket_settings'] = {**body.get('websocket_settings', {}),
                                          'per_participant_audio': {'url': socket, 'sample_rate': 16000}}
        try:
            resp = await self._client.post("/api/v1/bots", json=body)
            resp.raise_for_status()
        except Exception:
            if session:
                await self._whisper.delete(f"/v1/realtime/sessions/{session['id']}")
            raise
        run = _Run(bot_id=resp.json()["id"], stream_id=session['id'] if session else None)
        self._runs[meeting_id] = run
        run.poller = asyncio.create_task(self._poll_loop(meeting_id, run))

    async def leave(self, meeting_id: str) -> None:
        run = self._runs.get(meeting_id)
        if run is None:
            return
        resp = await self._client.post(f"/api/v1/bots/{run.bot_id}/leave")
        if resp.status_code in (400, 404):
            # The bot never got into the room (blocked, still joining) or is already gone: there is nothing to leave.
            # Report it as a failed join so the meeting returns to a state where the bot can be called again.
            run.events.put_nowait(MeetingEvent("failed", "Đã huỷ kết nối bot"))
            if run.poller:
                run.poller.cancel()
            return
        resp.raise_for_status()

    def segments(self, meeting_id: str) -> AsyncIterator[Segment]:
        return self._drain(self._runs[meeting_id].segments)

    def events(self, meeting_id: str) -> AsyncIterator[MeetingEvent]:
        return self._drain(self._runs[meeting_id].events)

    async def release_orphans(self, is_active: Callable[[str], Awaitable[bool]]) -> int:
        """Make bots leave whose meeting no API process is listening to any more: they would only sit in the room
        (and keep a Chrome running) for nothing. `is_active` tells whether a meeting still has a listener."""
        mine = {run.bot_id for run in self._runs.values()}
        data = await self._get("/api/v1/bots", [("states", state) for state in _ACTIVE])
        released = 0
        for bot in data.get("results", []) if isinstance(data, dict) else []:
            meeting_id = (bot.get("metadata") or {}).get(_MEETING_KEY)
            if bot.get("id") in mine or (meeting_id and await is_active(meeting_id)):
                continue
            try:
                (await self._client.post(f"/api/v1/bots/{bot['id']}/leave")).raise_for_status()
                released += 1
            except httpx.HTTPError:
                log.warning("could not make bot %s leave", bot.get("id"))
        return released

    async def get_recording(self, meeting_id: str) -> str | None:
        return None  # downloading recordings is not implemented yet

    async def _poll_loop(self, meeting_id: str, run: _Run) -> None:
        seen: dict[tuple, _Utterance] = {}
        base_ts: int | None = None
        joined = waiting = False
        since: datetime | None = None
        last_state_check = float("-inf")
        draining_since: float | None = None
        try:
            while True:
                now = self._clock()
                if now - last_state_check >= self._state_every:
                    last_state_check = now
                    status = await self._get(f"/api/v1/bots/{run.bot_id}")
                    state = status.get("state", "")
                    if state == "waiting_room" and not waiting:
                        waiting = True
                        run.events.put_nowait(MeetingEvent("waiting", "Bot đang đứng ở phòng chờ của Meet. Trong cuộc họp, bấm Cho phép (Admit) để bot vào."))
                    if state in _JOINED and not joined:
                        joined = True
                        run.events.put_nowait(MeetingEvent("joined"))
                    if state == "fatal_error":
                        run.events.put_nowait(MeetingEvent("failed", "Bot gặp lỗi"))
                        break
                    if state in _GONE and joined:
                        if run.stream_id:
                            complete = await self._read_stream(meeting_id, run)
                            if complete:
                                run.events.put_nowait(MeetingEvent('ended'))
                                break
                            if draining_since is None and state != 'leaving':
                                draining_since = now
                            # Let Attendee close its audio sender and drain the final frames first.
                            can_finish = (not run.stream_connected or state in {'ended', 'data_deleted'} or
                                          (draining_since is not None and now - draining_since >= 5))
                            if state != 'leaving' and not run.stream_finishing and can_finish:
                                response = await self._whisper.post(f'/v1/realtime/sessions/{run.stream_id}/finish')
                                response.raise_for_status()
                                run.stream_finishing = True
                            if draining_since is not None and now - draining_since > self._drain_timeout:
                                raise TimeoutError('Whisper chưa xử lý xong audio cuối cuộc họp')
                        # Audio transcription tasks can still be running after the bot leaves.
                        # Wait for them before drafting minutes, instead of losing the last utterance.
                        elif self._final_segments and status.get("transcription_state") not in {"complete", "failed"}:
                            if draining_since is None:
                                draining_since = now
                            if now - draining_since > self._drain_timeout:
                                raise TimeoutError("Whisper chưa xử lý xong audio cuối cuộc họp")
                        else:
                            base_ts = await self._emit_new(meeting_id, run, seen, base_ts, now, None)
                            self._finish_all(meeting_id, run, seen)
                            if self._final_segments and status.get("transcription_state") == "failed":
                                run.events.put_nowait(MeetingEvent("failed", "Phiên âm audio thất bại; kiểm tra log Attendee và Whisper."))
                            else:
                                run.events.put_nowait(MeetingEvent("ended"))
                            break
                polled_at = datetime.now(timezone.utc)
                if run.stream_id:
                    await self._read_stream(meeting_id, run)
                else:
                    base_ts = await self._emit_new(meeting_id, run, seen, base_ts, now, since)
                since = polled_at - _OVERLAP
                self._finalize_idle(meeting_id, run, seen, now)
                await asyncio.sleep(min(self._poll, .15) if run.stream_id else self._poll)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("attendee polling failed for %s", meeting_id)
            run.events.put_nowait(MeetingEvent("failed", "Không đọc được transcript từ Attendee; kiểm tra log bot và Whisper."))
        finally:
            run.events.put_nowait(None)
            run.segments.put_nowait(None)
            if run.stream_id:
                try:
                    await self._whisper.delete(f'/v1/realtime/sessions/{run.stream_id}')
                except httpx.HTTPError:
                    log.warning('could not release Whisper session for %s', meeting_id)

    async def _read_stream(self, meeting_id: str, run: _Run) -> bool:
        response = await self._whisper.get(f'/v1/realtime/sessions/{run.stream_id}', params={'after': run.cursor})
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            raise RuntimeError(body['error'])
        for event in body['events']:
            segment = Segment(**{**event['segment'], 'meeting_id': meeting_id})
            run.segments.put_nowait(segment)
        run.cursor = body['cursor']
        run.stream_connected = bool(body.get('connected'))
        return bool(body['finished'])

    async def _emit_new(
        self, meeting_id: str, run: _Run, seen: dict[tuple, _Utterance], base_ts: int | None, now: float, since: datetime | None
    ) -> int | None:
        try:
            params = {"updated_after": since.isoformat()} if since else None
            utterances = await self._get(f"/api/v1/bots/{run.bot_id}/transcript", params)
        except httpx.HTTPStatusError:
            return base_ts  # no transcript yet
        for u in utterances if isinstance(utterances, list) else []:
            text = ((u.get("transcription") or {}).get("transcript") or "").strip()
            if not text:
                continue
            ts = int(u.get("timestamp_ms") or 0)
            if base_ts is None:
                base_ts = ts if ts > 10**11 else 0  # epoch timestamps -> relative to the first utterance
            key = (u.get("speaker_uuid") or u.get("speaker_name"), u.get("timestamp_ms"))
            utt = seen.get(key)
            if utt is None:
                utt = seen[key] = _Utterance(segment_id=f"seg_{run.bot_id}_{len(seen) + 1}")
            utt.speaker = u.get("speaker_name") or "Người nói"
            utt.lang = (u.get("transcription") or {}).get("language") or ""
            utt.start_ms = max(ts - base_ts, 0)
            utt.duration_ms = int(u.get("duration_ms") or 0)
            if text != utt.text:
                utt.text, utt.changed_at, utt.final = text, now, self._final_segments
                self._emit(meeting_id, run, utt, final=self._final_segments)
        return base_ts

    def _finalize_idle(self, meeting_id: str, run: _Run, seen: dict[tuple, _Utterance], now: float) -> None:
        """A text that stopped changing is a finished sentence."""
        for utt in seen.values():
            if not utt.final and utt.text and now - utt.changed_at >= self._stable:
                utt.final = True
                self._emit(meeting_id, run, utt, final=True)

    def _finish_all(self, meeting_id: str, run: _Run, seen: dict[tuple, _Utterance]) -> None:
        """The meeting is over: whatever is still a partial is as final as it will get."""
        for utt in seen.values():
            if not utt.final and utt.text:
                utt.final = True
                self._emit(meeting_id, run, utt, final=True)

    def _emit(self, meeting_id: str, run: _Run, utt: _Utterance, final: bool) -> None:
        run.segments.put_nowait(
            Segment(
                id=utt.segment_id,
                meeting_id=meeting_id,
                speaker=utt.speaker,
                start_ms=utt.start_ms,
                end_ms=utt.start_ms + utt.duration_ms,
                text=utt.text,
                lang=utt.lang,
                is_final=final,
                source=self._source,
            )
        )

    async def _get(self, path: str, params: dict | list | None = None) -> Any:
        resp = await self._client.get(path, params=params)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    async def _drain(queue: asyncio.Queue):
        while (item := await queue.get()) is not None:
            yield item
