from __future__ import annotations

from dataclasses import dataclass, field

from meetmind.modules.live.models.transcript import Segment


# Câu trả lời cho câu hỏi về cuộc họp.
@dataclass
class Answer:
    text: str                                               # nội dung trả lời
    sources: list[Segment] = field(default_factory=list)    # các câu nói dùng làm căn cứ
