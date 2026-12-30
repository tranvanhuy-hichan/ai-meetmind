from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from meetmind.modules.meeting.models.meeting import Role


# Công việc theo dõi sau họp.
@dataclass
class Task:
    id: str                        # mã riêng
    meeting_id: str                # từ phiên nào
    task: str                      # việc gì
    owner: str = ""                # người làm, ghi như trong biên bản
    owner_id: str | None = None    # người dự tương ứng, nếu xác định được
    due_date: str = ""             # hạn, ghi như lời nói
    due_on: date | None = None     # ngày hạn cụ thể, nếu xác định được
    position: int = 0              # thứ tự trong biên bản
    is_done: bool = False          # đã xong chưa


# Một dòng trong danh sách công việc.
@dataclass
class ListedTask:
    task: Task            # công việc
    meeting_title: str    # tên phiên họp
    role: str             # vai trò của người xem trong phiên đó


def can_update(task: Task, user_id: str, role: str) -> bool:
    return task.owner_id == user_id or Role(role).can_manage
