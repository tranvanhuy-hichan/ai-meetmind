from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator

from meetmind.integrations.bot.demo_script import SCRIPT
from meetmind.modules.live.models.transcript import MeetingEvent, Segment


@dataclass
class _Run:
    segments: asyncio.Queue = field(default_factory=asyncio.Queue)
    events: asyncio.Queue = field(default_factory=asyncio.Queue)
    task: asyncio.Task | None = None
    finished: bool = False
    recording: str | None = None


class FakeBot:
    def __init__(self, speed: float = 1.0, gap_s: float = 3.0, script: list[dict] | None = None):
        self._speed = max(speed, 0.01)
        self._gap = gap_s
        if script is None:
            script = SCRIPT
        self._script = script
        self._runs: dict[str, _Run] = {}

    async def join(self, meeting_id: str, meet_url: str) -> None:
        run = _Run()
        self._runs[meeting_id] = run
        run.task = asyncio.create_task(self._play(meeting_id, run))

    async def leave(self, meeting_id: str) -> None:
        run = self._runs.get(meeting_id)
        if run is None:
            return
        if run.task is not None:
            run.task.cancel()
        self._finish(run)

    def segments(self, meeting_id: str) -> AsyncIterator[Segment]:
        return self._drain(self._runs[meeting_id].segments)

    def events(self, meeting_id: str) -> AsyncIterator[MeetingEvent]:
        return self._drain(self._runs[meeting_id].events)

    async def start_recording(self, meeting_id: str, path: str) -> None:
        self._runs[meeting_id].recording = path

    async def stop_recording(self, meeting_id: str) -> None:
        self._finish_recording(self._runs[meeting_id])

    @staticmethod
    def _finish_recording(run: _Run) -> None:
        path = run.recording
        run.recording = None
        if path is None:
            return
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(bytes(64000))
        run.events.put_nowait(MeetingEvent("recorded", path))

    async def get_recording(self, meeting_id: str) -> str | None:
        return None

    async def _play(self, meeting_id: str, run: _Run) -> None:
        try:
            await self._sleep(1.0)
            run.events.put_nowait(MeetingEvent("waiting", "Bot đang đứng ở phòng chờ của Meet. Trong cuộc họp, bấm Cho phép (Admit) để bot vào."))
            await self._sleep(2.0)
            run.events.put_nowait(MeetingEvent("joined"))

            clock_ms = 0
            for line in self._script:
                duration_ms = await self._play_line(meeting_id, run, line, clock_ms)
                clock_ms += duration_ms + 800
                await self._sleep(self._gap / 2)
            self._finish(run)
        except asyncio.CancelledError:
            pass

    async def _play_line(self, meeting_id: str, run: _Run, line: dict, start_ms: int) -> int:
        segment_id = f"seg_{uuid.uuid4().hex[:10]}"
        words = line["text"].split()
        duration_ms = max(1500, len(words) * 380)

        half_count = max(1, len(words) // 2)
        half_text = " ".join(words[:half_count])
        half_end_ms = start_ms + duration_ms // 2
        partial = self._demo_segment(meeting_id, segment_id, line, start_ms, half_end_ms, half_text, False)
        run.segments.put_nowait(partial)
        await self._sleep(self._gap / 2)

        end_ms = start_ms + duration_ms
        final = self._demo_segment(meeting_id, segment_id, line, start_ms, end_ms, line["text"], True)
        run.segments.put_nowait(final)
        return duration_ms

    @staticmethod
    def _demo_segment(
        meeting_id: str, segment_id: str, line: dict, start_ms: int, end_ms: int, text: str, is_final: bool
    ) -> Segment:
        return Segment(
            id=segment_id,
            meeting_id=meeting_id,
            speaker=line["speaker"],
            lang=line["lang"],
            start_ms=start_ms,
            source="demo",
            end_ms=end_ms,
            text=text,
            is_final=is_final,
        )

    def _finish(self, run: _Run) -> None:
        if run.finished:
            return
        run.finished = True
        self._finish_recording(run)
        run.events.put_nowait(MeetingEvent("ended"))
        run.events.put_nowait(None)
        run.segments.put_nowait(None)

    async def _sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds / self._speed)

    @staticmethod
    async def _drain(queue: asyncio.Queue):
        while True:
            item = await queue.get()
            if item is None:
                return
            yield item
