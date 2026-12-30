from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base
from meetmind.modules.live.models.transcript import Segment


# Câu trả lời cho câu hỏi về cuộc họp.
@dataclass
class Answer:
    text: str                                               # nội dung trả lời
    sources: list[Segment] = field(default_factory=list)    # các câu nói dùng làm căn cứ


# Vector của một câu nói, dùng để tìm câu liên quan tới câu hỏi.
class SegmentVector(Base):
    __tablename__ = "segment_vectors"
    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.id"), primary_key=True)    # câu nào
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)          # phiên nào
    model: Mapped[str] = mapped_column(String(64))                                          # model tạo vector
    vector: Mapped[list] = mapped_column(JSON)                                              # dãy số
