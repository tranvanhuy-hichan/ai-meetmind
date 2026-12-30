from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class RecordingStatus(str, Enum):
    RECORDING = "recording"
    SAVING = "saving"
    READY = "ready"
    FAILED = "failed"


@dataclass
class Recording:
    """The sound of a meeting, from when someone pressed record until they stopped it."""

    id: str
    meeting_id: str
    status: str
    started_at: datetime
    duration_ms: int = 0
    size: int = 0
