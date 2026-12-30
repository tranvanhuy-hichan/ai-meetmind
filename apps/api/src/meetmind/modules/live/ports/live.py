from __future__ import annotations

from typing import AsyncIterator, Protocol

from meetmind.modules.live.models.transcript import MeetingEvent, Segment, Translation
from meetmind.modules.live.models.worker import Worker, WorkerKind


class MeetingBot(Protocol):
    """Joins a meeting on an external platform and reports what is said."""

    async def join(self, meeting_id: str, meet_url: str) -> None: ...

    async def leave(self, meeting_id: str) -> None: ...

    def segments(self, meeting_id: str) -> AsyncIterator[Segment]:
        """Live transcript segments. Finishes when the meeting is over."""
        ...

    def events(self, meeting_id: str) -> AsyncIterator[MeetingEvent]: ...

    async def get_recording(self, meeting_id: str) -> str | None:
        """Local path of the recording after the meeting, if available."""
        ...


class RecordingBot(Protocol):
    """A bot that hears the sound itself and so can write it down."""

    async def start_recording(self, meeting_id: str, path: str) -> None: ...

    async def stop_recording(self, meeting_id: str) -> None:
        """A `recorded` event follows, with the path, once the file is complete."""
        ...


class ASR(Protocol):
    async def transcribe_file(self, path: str, lang: str | None = None) -> list[Segment]: ...


class Translator(Protocol):
    async def translate(
        self,
        segments: list[Segment],
        target_lang: str,
        context: list[Segment] | None = None,
        glossary: dict[str, str] | None = None,
    ) -> list[Translation]: ...


class WorkerRegistry(Protocol):
    """The worker machines that are there now. One that is not announced again within 30 seconds is forgotten."""

    async def announce(self, kind: WorkerKind, worker: Worker) -> None: ...

    async def withdraw(self, kind: WorkerKind, worker: Worker) -> None: ...

    async def alive(self, kind: WorkerKind) -> list[Worker]: ...


class TranscriptRepository(Protocol):
    # transcript
    async def add_segment(self, seg: Segment) -> None: ...
    async def list_segments(self, meeting_id: str) -> list[Segment]: ...
    async def save_translation(self, tr: Translation) -> None: ...
    async def list_translations(self, meeting_id: str, lang: str) -> dict[str, Translation]: ...
