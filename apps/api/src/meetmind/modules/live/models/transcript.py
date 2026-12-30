from __future__ import annotations

from dataclasses import dataclass


# Một câu nói đã phiên âm.
@dataclass
class Segment:
    id: str                              # mã riêng
    meeting_id: str                      # thuộc phiên họp nào
    speaker: str                         # tên người nói
    start_ms: int                        # bắt đầu, mili giây từ đầu phiên
    end_ms: int                          # kết thúc, mili giây từ đầu phiên
    text: str                            # lời nói
    lang: str = ""                       # mã ngôn ngữ, ví dụ vi, en
    participant_id: str | None = None    # mã người nói, nếu biết
    is_final: bool = True                # False: bản tạm, còn có thể đổi
    source: str = ""                     # nguồn tạo ra chữ, ví dụ whisper
    spoken_at_ms: int | None = None      # giờ thật lúc nói, để tìm câu trong bản ghi âm


# Bản dịch của một câu.
@dataclass
class Translation:
    segment_id: str     # dịch câu nào
    target_lang: str    # dịch sang ngôn ngữ nào
    text: str           # bản dịch
    model: str = ""     # model đã dịch


# Sự kiện bot báo về.
@dataclass
class MeetingEvent:
    type: str           # joined | waiting | recorded | failed | ended
    detail: str = ""    # thông tin thêm; với recorded là đường dẫn file âm thanh
