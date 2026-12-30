from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from meetmind.modules.recording.recording_model import Recording


class AudioEncoder(Protocol):
    async def encode(self, pcm_path: Path) -> bytes:
        """Raw 16 kHz mono 16-bit sound in, an AAC file (.m4a) out."""
        ...


class RecordingRepository(Protocol):
    async def add(self, meeting_id: str) -> Recording: ...

    async def get(self, recording_id: str) -> Recording | None: ...

    async def list_for(self, meeting_id: str) -> list[Recording]:
        """Oldest first."""
        ...

    async def update(self, recording_id: str, **fields: Any) -> None: ...

    async def delete(self, recording_id: str) -> None: ...
