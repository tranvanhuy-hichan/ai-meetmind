from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from meetmind.api.container import Container
from meetmind.api.deps import current_user, get_container
from meetmind.application.services.tasks import can_update
from meetmind.domain.models import ListedTask, Task, User

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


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


def _listed_view(listed: ListedTask, user_id: str) -> dict:
    return {**task_view(listed.task, user_id, listed.role), "meeting_title": listed.meeting_title}


@router.get("")
async def list_tasks(
    scope: Literal["mine", "all"] = "all",
    state: Literal["open", "done"] = "open",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(current_user),
    c: Container = Depends(get_container),
) -> dict:
    found = await c.tasks.page(user.id, scope == "mine", state == "done", page, page_size)
    items = [_listed_view(listed, user.id) for listed in found.items]
    return {"items": items, "page": page, "page_size": page_size, "total": found.total}


@router.patch("/{task_id}")
async def set_done(task_id: str, body: DoneBody, user: User = Depends(current_user), c: Container = Depends(get_container)) -> dict:
    await c.tasks.set_done(task_id, user.id, body.is_done)
    return {"ok": True}
