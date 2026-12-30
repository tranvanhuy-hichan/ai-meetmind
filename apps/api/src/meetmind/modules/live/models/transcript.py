from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import BigInteger, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base


# Một câu nói đã phiên âm.
class Segment(Base):
    __tablename__ = "segments"
    __allow_unmapped__ = True                                                         # có trường không phải cột
    id: Mapped[str] = mapped_column(String(64), primary_key=True)                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)    # thuộc phiên họp nào
    speaker: Mapped[str] = mapped_column(String(120))                                 # tên người nói
    start_ms: Mapped[int] = mapped_column(Integer)                                    # bắt đầu, mili giây từ đầu phiên
    end_ms: Mapped[int] = mapped_column(Integer)                                      # kết thúc, mili giây từ đầu phiên
    text: Mapped[str] = mapped_column(Text)                                           # lời nói
    lang: Mapped[str] = mapped_column(String(8), default="")                          # mã ngôn ngữ, ví dụ vi, en
    participant_id: Mapped[str | None] = mapped_column(String(64), default=None)      # mã người nói, nếu biết
    is_final: bool = True                                                             # False: bản tạm, còn có thể đổi
    source: Mapped[str] = mapped_column(String(24), default="")                       # nguồn tạo ra chữ, ví dụ whisper
    spoken_at_ms: Mapped[int | None] = mapped_column(BigInteger, default=None)        # giờ thật lúc nói, để tìm câu trong bản ghi âm
    search_text: Mapped[str | None] = mapped_column(Text, default=None)               # lời nói đã bỏ dấu, để tìm kiếm


# Bản dịch của một câu.
class Translation(Base):
    __tablename__ = "translations"
    segment_id: Mapped[str] = mapped_column(ForeignKey("segments.id"), primary_key=True)    # dịch câu nào
    target_lang: Mapped[str] = mapped_column(String(8), primary_key=True)                   # dịch sang ngôn ngữ nào
    text: Mapped[str] = mapped_column(Text)                                                 # bản dịch
    model: Mapped[str] = mapped_column(String(64), default="")                              # model đã dịch


# Sự kiện bot báo về.
@dataclass
class MeetingEvent:
    type: str           # joined | waiting | recorded | failed | ended
    detail: str = ""    # thông tin thêm; với recorded là đường dẫn file âm thanh
