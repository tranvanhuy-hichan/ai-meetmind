from __future__ import annotations

from dataclasses import dataclass


# Một email cần gửi.
@dataclass
class EmailMessage:
    to: str         # người nhận
    subject: str    # tiêu đề
    body: str       # nội dung


# Một trang kết quả.
@dataclass
class Page:
    items: list    # các dòng trong trang
    total: int     # tổng số dòng của mọi trang
