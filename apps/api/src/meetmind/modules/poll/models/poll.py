from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


# Một cuộc bỏ phiếu.
@dataclass
class Poll:
    id: str                                           # mã riêng
    meeting_id: str                                   # trong phiên nào
    question: str                                     # câu hỏi
    options: list[str]                                # các lựa chọn
    is_multiple: bool                                 # được chọn nhiều đáp án
    created_at: datetime                              # lúc tạo
    closed_at: datetime | None = None                 # lúc đóng, None: còn mở
    revision: int = 0                                 # tăng mỗi lần đổi, để kết quả cũ không đè kết quả mới
    votes: list[int] = field(default_factory=list)    # số phiếu của từng lựa chọn
    voter_count: int = 0                              # số người đã bỏ phiếu
