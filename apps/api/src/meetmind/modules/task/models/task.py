from __future__ import annotations

from datetime import datetime
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base
from meetmind.modules.meeting.models.meeting import Role


# Công việc theo dõi sau họp.
class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)                    # từ phiên nào
    task: Mapped[str] = mapped_column(Text)                                                           # việc gì
    owner: Mapped[str] = mapped_column(Text, default="")                                              # người làm, ghi như trong biên bản
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, default=None)    # người dự tương ứng, nếu xác định được
    due_date: Mapped[str] = mapped_column(Text, default="")                                           # hạn, ghi như lời nói
    due_on: Mapped[date | None] = mapped_column(Date, default=None)                                   # ngày hạn cụ thể, nếu xác định được
    position: Mapped[int] = mapped_column(Integer, default=0)                                         # thứ tự trong biên bản
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)                                     # đã xong chưa
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)           # lúc làm xong
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)       # lúc đã gửi email nhắc


# Một dòng trong danh sách công việc.
@dataclass
class ListedTask:
    task: Task            # công việc
    meeting_title: str    # tên phiên họp
    role: str             # vai trò của người xem trong phiên đó


def can_update(task: Task, user_id: str, role: str) -> bool:
    return task.owner_id == user_id or Role(role).can_manage
