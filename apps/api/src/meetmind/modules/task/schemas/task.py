from __future__ import annotations

from pydantic import BaseModel

from meetmind.modules.task.models.task import ListedTask, Task, can_update


class DoneBody(BaseModel):
    is_done: bool


def task_view(task: Task, user_id: str, role: str) -> dict:
    return {
        "id": task.id,
        "meeting_id": task.meeting_id,
        "task": task.task,
        "owner": task.owner,
        "is_mine": task.owner_id == user_id,
        "due_date": task.due_date,
        "due_on": task.due_on,
        "is_done": task.is_done,
        "can_update": can_update(task, user_id, role),
    }


def listed_task_view(listed: ListedTask, user_id: str) -> dict:
    view = task_view(listed.task, user_id, listed.role)
    view["meeting_title"] = listed.meeting_title
    return view
