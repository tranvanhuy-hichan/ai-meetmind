from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


# Một quyết định trong biên bản.
@dataclass
class Decision:
    text: str                                 # nội dung
    evidence_segment_id: str | None = None    # câu nói làm căn cứ


# Một việc cần làm trong biên bản.
@dataclass
class ActionItem:
    task: str                                 # việc gì
    owner: str = ""                           # ai làm
    due_date: str = ""                        # hạn, ghi như lời nói
    evidence_segment_id: str | None = None    # câu nói làm căn cứ
    id: str = ""                              # mã công việc theo dõi, rỗng khi chưa lưu


# Nội dung biên bản.
@dataclass
class Minutes:
    summary: str = ""                                               # tóm tắt
    topics: list[str] = field(default_factory=list)                 # các chủ đề
    decisions: list[Decision] = field(default_factory=list)         # các quyết định
    action_items: list[ActionItem] = field(default_factory=list)    # các việc cần làm


# Biên bản đã lưu của một phiên.
@dataclass
class MinutesRecord:
    meeting_id: str                       # của phiên nào
    minutes: Minutes                      # nội dung
    status: str = "draft"                 # draft: nháp | final: đã chốt
    updated_at: datetime | None = None    # lần sửa cuối
