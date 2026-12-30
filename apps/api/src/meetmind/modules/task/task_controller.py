from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from meetmind.app.container import Container
from meetmind.app.deps import current_user, get_container
from meetmind.modules.auth.auth_model import User
from meetmind.modules.task.task_mapper import _listed_view
from meetmind.modules.task.task_schema import DoneBody

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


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
