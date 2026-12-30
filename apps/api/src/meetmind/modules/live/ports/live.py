from __future__ import annotations

from typing import AsyncIterator, Protocol

from meetmind.modules.live.models.transcript import MeetingEvent, Segment, Translation
from meetmind.modules.live.models.worker import Worker, WorkerKind


class MeetingBot(Protocol):
    async def join(self, meeting_id: str, meet_url: str) -> None: ...

    async def leave(self, meeting_id: str) -> None: ...

    def segments(self, meeting_id: str) -> AsyncIterator[Segment]:
        ...

    def events(self, meeting_id: str) -> AsyncIterator[MeetingEvent]: ...

    async def get_recording(self, meeting_id: str) -> str | None:
        ...


class RecordingBot(Protocol):
    async def start_recording(self, meeting_id: str, path: str) -> None: ...

    async def stop_recording(self, meeting_id: str) -> None:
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
    async def announce(self, kind: WorkerKind, worker: Worker) -> None: ...

    async def withdraw(self, kind: WorkerKind, worker: Worker) -> None: ...

    async def alive(self, kind: WorkerKind) -> list[Worker]: ...
