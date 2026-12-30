from __future__ import annotations

from meetmind.common.errors import NotFound, PermissionDenied
from meetmind.common.models import Page
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.task.models.task import Task, can_update
from meetmind.modules.task.repositories.task import TaskRepository


class TaskService:
    def __init__(self, tasks: TaskRepository, access: AccessService):
        self._tasks = tasks
        self._access = access

    async def page(self, user_id: str, only_mine: bool, is_done: bool, page: int, page_size: int) -> Page:
        return await self._tasks.find(user_id, only_mine, is_done, page, page_size)

    async def list_for(self, meeting_id: str) -> list[Task]:
        return await self._tasks.list_for(meeting_id)

    async def set_done(self, task_id: str, user_id: str, is_done: bool) -> None:
        task = await self._tasks.get(task_id)
        if task is None:
            raise NotFound("Không tìm thấy công việc")
        actor = await self._access.require_member(task.meeting_id, user_id)
        if not can_update(task, user_id, actor.role.value):
            raise PermissionDenied("Chỉ người phụ trách hoặc chủ trì mới cập nhật được công việc này")
        await self._tasks.set_done(task_id, is_done)
