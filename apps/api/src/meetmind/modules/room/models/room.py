from __future__ import annotations

from dataclasses import dataclass


# Một kết nối WebSocket đang ở trong phòng.
@dataclass
class Connection:
    conn_id: str               # mã kết nối, mỗi tab một mã
    meeting_id: str            # phòng nào
    user_id: str               # người nào
    name: str                  # tên
    lang: str | None = None    # ngôn ngữ phụ đề, None: bản gốc, không dịch


# Một người đang giơ tay.
@dataclass
class RaisedHand:
    user_id: str        # người nào
    name: str           # tên
    raised_at: float    # lúc giơ, dùng để xếp thứ tự


# Người đang trình bày tài liệu.
@dataclass
class PresenterState:
    user_id: str                    # người nào
    name: str                       # tên
    position: dict | None = None    # đang xem đâu: tài liệu, trang, độ cuộn, mức phóng
    seq: int = 0                    # tăng mỗi lần đổi, để bỏ qua tin đến trễ
