from __future__ import annotations

from dataclasses import field
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


# Một cuộc bỏ phiếu.
class Poll(Base):
    __tablename__ = "polls"
    __allow_unmapped__ = True                                                                         # có trường không phải cột
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)                    # trong phiên nào
    question: Mapped[str] = mapped_column(String(300))                                                # câu hỏi
    options: Mapped[list[str]] = mapped_column(JSON)                                                  # các lựa chọn
    is_multiple: Mapped[bool] = mapped_column(Boolean)                                                # được chọn nhiều đáp án
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc tạo
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)         # lúc đóng, None: còn mở
    revision: Mapped[int] = mapped_column(Integer, default=0)                                         # tăng mỗi lần đổi, để kết quả cũ không đè kết quả mới
    votes: list[int] = field(default_factory=list)                                                    # số phiếu của từng lựa chọn
    voter_count: int = 0                                                                              # số người đã bỏ phiếu


# Một lựa chọn của một người trong cuộc bỏ phiếu.
class PollVote(Base):
    __tablename__ = "poll_votes"
    poll_id: Mapped[str] = mapped_column(ForeignKey("polls.id"), primary_key=True)    # cuộc bỏ phiếu nào
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)    # người nào
    option_idx: Mapped[int] = mapped_column(Integer, primary_key=True)                # chọn đáp án số mấy
