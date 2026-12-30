from __future__ import annotations

from dataclasses import dataclass, field

from meetmind.modules.live.models.transcript import Segment


@dataclass
class Answer:
    """An answer about a meeting, with the sentences it was taken from."""

    text: str
    sources: list[Segment] = field(default_factory=list)
