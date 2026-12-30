from dataclasses import dataclass


@dataclass(frozen=True)
class RecognitionSpan:
    start_ms: int
    end_ms: int
    text: str
    lang: str
