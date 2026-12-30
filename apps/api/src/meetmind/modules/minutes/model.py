from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Decision:
    text: str
    evidence_segment_id: str | None = None


@dataclass
class ActionItem:
    task: str
    owner: str = ""
    due_date: str = ""
    evidence_segment_id: str | None = None
    id: str = ""  # of the task that follows it; empty until the minutes are saved


@dataclass
class Minutes:
    summary: str = ""
    topics: list[str] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)


@dataclass
class MinutesRecord:
    meeting_id: str
    minutes: Minutes
    status: str = "draft"  # draft | final
    updated_at: datetime | None = None
