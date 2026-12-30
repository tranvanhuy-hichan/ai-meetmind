from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


# Trạng thái bản ghi âm.
class RecordingStatus(str, Enum):
    RECORDING = "recording"    # đang ghi
    SAVING = "saving"          # đang lưu
    READY = "ready"            # nghe được
    FAILED = "failed"          # lỗi


# Một bản ghi âm cuộc họp.
@dataclass
class Recording:
    id: str                 # mã riêng
    meeting_id: str         # của phiên nào
    status: str             # một giá trị của RecordingStatus
    started_at: datetime    # lúc bắt đầu ghi
    duration_ms: int = 0    # độ dài, mili giây
    size: int = 0           # dung lượng, byte
