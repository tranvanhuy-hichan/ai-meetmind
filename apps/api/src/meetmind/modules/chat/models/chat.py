from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


# Một tin nhắn chat trong phiên họp.
@dataclass
class ChatMessage:
    id: str                 # mã riêng
    meeting_id: str         # thuộc phiên họp nào
    user_id: str            # người gửi
    name: str               # tên người gửi lúc gửi
    text: str               # nội dung
    created_at: datetime    # lúc gửi
