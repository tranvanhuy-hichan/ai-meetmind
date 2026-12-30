from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Segment:
    id: str
    meeting_id: str
    speaker: str
    start_ms: int
    end_ms: int
    text: str
    lang: str = ""
    participant_id: str | None = None
    is_final: bool = True
    source: str = ""
    spoken_at_ms: int | None = None  # wall clock, to find the sentence in a recording


@dataclass
class Translation:
    segment_id: str
    target_lang: str
    text: str
    model: str = ""


@dataclass
class MeetingEvent:
    type: str  # joined | waiting | recorded (detail: path of the audio) | failed | ended
    detail: str = ""
