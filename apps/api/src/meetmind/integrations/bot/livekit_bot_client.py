"""Listens to a LiveKit room and has every microphone transcribed on its own, so speaker names are always right."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Awaitable, Callable

from livekit import rtc

from meetmind.modules.live.models.transcript import MeetingEvent, Segment
from meetmind.modules.meeting.models.platform import livekit_room
from meetmind.integrations.audio.loudest_microphone import LoudestMicrophone
from meetmind.integrations.audio.audio_mixer import AudioMixer
from meetmind.integrations.meet.livekit_room_client import LiveKitRooms
from meetmind.integrations.speech.whisper_stream_client import SAMPLE_RATE, WhisperClient, WhisperStream

log = logging.getLogger(__name__)

_FRAME_MS = 100
_READ_EVERY_S = 0.15
_DRAIN_TIMEOUT_S = 330


@dataclass
class _Run:
    room: rtc.Room
    transcript: WhisperStream
    segments: asyncio.Queue = field(default_factory=asyncio.Queue)
    events: asyncio.Queue = field(default_factory=asyncio.Queue)
    microphones: dict[str, asyncio.Task] = field(default_factory=dict)  # track id -> task that forwards its audio
    stopping: bool = False
    empty_since: float | None = None
    watcher: asyncio.Task | None = None
    mixer: AudioMixer | None = None  # set while the host records the sound
    recording_since: float = 0.0
    gate: LoudestMicrophone | None = None  # set when everybody sits in one room


class LiveKitBot:
    def __init__(
        self,
        rooms: LiveKitRooms,
        whisper: WhisperClient,
        empty_timeout_s: float = 300,
        is_same_room: Callable[[str], Awaitable[bool]] | None = None,
    ):
        self._is_same_room = is_same_room
        self._rooms = rooms
        self._whisper = whisper
        self._empty_timeout = empty_timeout_s
        self._runs: dict[str, _Run] = {}

    async def join(self, meeting_id: str, meet_url: str) -> None:
        run = _Run(room=rtc.Room(), transcript=await self._whisper.open())
        if self._is_same_room is not None and await self._is_same_room(meeting_id):
            run.gate = LoudestMicrophone()
        self._listen(run)
        token = self._rooms.issue_bot_token(livekit_room(meeting_id))
        try:
            await run.room.connect(self._rooms.url, token, rtc.RoomOptions(auto_subscribe=False))
        except Exception:
            await run.transcript.close()
            raise
        for participant in run.room.remote_participants.values():
            for publication in participant.track_publications.values():
                self._subscribe_microphone(publication)
        self._runs[meeting_id] = run
        run.events.put_nowait(MeetingEvent("joined"))
        run.watcher = asyncio.create_task(self._watch(meeting_id, run))

    async def leave(self, meeting_id: str) -> None:
        run = self._runs.get(meeting_id)
        if run is not None:
            run.stopping = True

    async def start_recording(self, meeting_id: str, path: str) -> None:
        run = self._runs[meeting_id]
        self._finish_recording(run)
        run.recording_since = time.monotonic()
        run.mixer = AudioMixer(Path(path))

    async def stop_recording(self, meeting_id: str) -> None:
        self._finish_recording(self._runs[meeting_id])

    @staticmethod
    def _finish_recording(run: _Run) -> None:
        mixer, run.mixer = run.mixer, None
        if mixer is None:
            return
        mixer.close(time.monotonic() - run.recording_since)
        run.events.put_nowait(MeetingEvent("recorded", str(mixer.path)))

    def segments(self, meeting_id: str) -> AsyncIterator[Segment]:
        return self._drain(self._runs[meeting_id].segments)

    def events(self, meeting_id: str) -> AsyncIterator[MeetingEvent]:
        return self._drain(self._runs[meeting_id].events)

    async def get_recording(self, meeting_id: str) -> str | None:
        return None  # only the transcript is kept

    # --- audio in ---------------------------------------------------------------------------------------------

    def _listen(self, run: _Run) -> None:
        """Only microphones are subscribed to: no video, and no sound of a shared screen."""

        @run.room.on("track_published")
        def on_published(publication: rtc.RemoteTrackPublication, _: rtc.RemoteParticipant) -> None:
            self._subscribe_microphone(publication)

        @run.room.on("track_subscribed")
        def on_subscribed(
            track: rtc.Track, publication: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant
        ) -> None:
            run.microphones[publication.sid] = asyncio.create_task(self._forward(run, track, participant))

        @run.room.on("track_unsubscribed")
        def on_unsubscribed(
            _: rtc.Track, publication: rtc.RemoteTrackPublication, __: rtc.RemoteParticipant
        ) -> None:
            task = run.microphones.pop(publication.sid, None)
            if task is not None:
                task.cancel()

        @run.room.on("disconnected")
        def on_disconnected(_: object) -> None:
            run.stopping = True

    @staticmethod
    def _subscribe_microphone(publication: rtc.RemoteTrackPublication) -> None:
        if publication.source == rtc.TrackSource.SOURCE_MICROPHONE:
            publication.set_subscribed(True)

    @staticmethod
    async def _forward(run: _Run, track: rtc.Track, participant: rtc.RemoteParticipant) -> None:
        stream = rtc.AudioStream.from_track(
            track=track, sample_rate=SAMPLE_RATE, num_channels=1, frame_size_ms=_FRAME_MS
        )
        try:
            async for event in stream:
                name = participant.name or "Người nói"
                now_ms = int(time.time() * 1000)
                pcm = bytes(event.frame.data)
                if run.gate is not None and not run.gate.keeps(track.sid, pcm, time.monotonic()):
                    pcm = bytes(len(pcm))  # silence, not nothing: the sentences of this microphone still end on time
                if run.mixer is not None:
                    run.mixer.add(track.sid, pcm, time.monotonic() - run.recording_since)
                await run.transcript.send(participant.identity, name, pcm, now_ms)
        finally:
            await stream.aclose()

    # --- transcript out ---------------------------------------------------------------------------------------

    async def _watch(self, meeting_id: str, run: _Run) -> None:
        outcome = MeetingEvent("ended")
        try:
            await self._transcribe_until_stopped(meeting_id, run)
            await self._close_room(meeting_id, run)
            await self._drain_transcript(meeting_id, run)
        except asyncio.CancelledError:
            raise
        except Exception:
            # People can go on talking in the room; the host is told and can start the transcript again.
            log.exception("transcription of the LiveKit room for %s failed", meeting_id)
            outcome = MeetingEvent("failed", "Phiên âm bị gián đoạn")
        finally:
            await self._stop_listening(run)
            self._finish_recording(run)  # before the last event: it has to be saved with the meeting
            await run.transcript.close()
            self._runs.pop(meeting_id, None)
            run.segments.put_nowait(None)
            run.events.put_nowait(outcome)
            run.events.put_nowait(None)

    async def _transcribe_until_stopped(self, meeting_id: str, run: _Run) -> None:
        while not run.stopping and not self._is_empty_for_too_long(run):
            await self._read_transcript(meeting_id, run)
            await asyncio.sleep(_READ_EVERY_S)

    async def _close_room(self, meeting_id: str, run: _Run) -> None:
        await self._stop_listening(run)
        try:
            await self._rooms.close(livekit_room(meeting_id))
        except Exception:
            log.exception("could not close the LiveKit room of %s; it closes once everybody has left", meeting_id)

    async def _drain_transcript(self, meeting_id: str, run: _Run) -> None:
        """The meeting is over, so a problem with the last sentence must not keep it from getting its minutes."""
        try:
            await run.transcript.finish()
            await asyncio.wait_for(self._read_until_finished(meeting_id, run), _DRAIN_TIMEOUT_S)
        except Exception:
            log.exception("the end of the transcript of %s may be missing", meeting_id)

    async def _read_transcript(self, meeting_id: str, run: _Run) -> bool:
        segments, finished = await run.transcript.read(meeting_id)
        for segment in segments:
            run.segments.put_nowait(segment)
        return finished

    async def _read_until_finished(self, meeting_id: str, run: _Run) -> None:
        while not await self._read_transcript(meeting_id, run):
            await asyncio.sleep(_READ_EVERY_S)

    def _is_empty_for_too_long(self, run: _Run) -> bool:
        if run.room.remote_participants:
            run.empty_since = None
            return False
        if run.empty_since is None:
            run.empty_since = time.monotonic()
        return time.monotonic() - run.empty_since >= self._empty_timeout

    @staticmethod
    async def _stop_listening(run: _Run) -> None:
        tasks = list(run.microphones.values())
        run.microphones.clear()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await run.room.disconnect()

    @staticmethod
    async def _drain(queue: asyncio.Queue):
        while (item := await queue.get()) is not None:
            yield item
