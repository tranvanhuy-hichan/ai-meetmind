from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


# Trạng thái bản ghi âm.
class RecordingStatus(str, Enum):
    RECORDING = "recording"    # đang ghi
    SAVING = "saving"          # đang lưu
    READY = "ready"            # nghe được
    FAILED = "failed"          # lỗi


# Một bản ghi âm cuộc họp.
class Recording(Base):
    __tablename__ = "recordings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)                    # của phiên nào
    status: Mapped[str] = mapped_column(String(12))                                                   # một giá trị của RecordingStatus
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc bắt đầu ghi
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)                                      # độ dài, mili giây
    size: Mapped[int] = mapped_column(Integer, default=0)                                             # dung lượng, byte
