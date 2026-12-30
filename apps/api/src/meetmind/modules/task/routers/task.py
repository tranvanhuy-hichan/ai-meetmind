from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.task.schemas.task import DoneBody, listed_task_view

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("")
async def list_tasks(
    user: CurrentUser,
    c: AppContainer,
    scope: Literal["mine", "all"] = "all",
    state: Literal["open", "done"] = "open",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> dict:
    only_mine = scope == "mine"
    is_done = state == "done"
    found = await c.tasks.page(user.id, only_mine, is_done, page, page_size)
    items = [listed_task_view(listed, user.id) for listed in found.items]
    return {"items": items, "page": page, "page_size": page_size, "total": found.total}


@router.patch("/{task_id}")
async def set_done(task_id: str, body: DoneBody, user: CurrentUser, c: AppContainer) -> dict:
    await c.tasks.set_done(task_id, user.id, body.is_done)
    return {"ok": True}
