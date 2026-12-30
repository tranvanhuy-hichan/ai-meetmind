from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from meetmind.modules.meeting.models.meeting import Role


@dataclass
class Task:
    """An action item of some minutes, followed until it is done."""

    id: str
    meeting_id: str
    task: str
    owner: str = ""  # as written in the minutes
    owner_id: str | None = None  # the participant it names, when that is clear
    due_date: str = ""  # as said in the meeting
    due_on: date | None = None  # the day it stands for, when that is clear
    position: int = 0
    is_done: bool = False


@dataclass
class ListedTask:
    task: Task
    meeting_title: str
    role: str  # of the reader, in that meeting


def can_update(task: Task, user_id: str, role: str) -> bool:
    return task.owner_id == user_id or Role(role).can_manage
