from __future__ import annotations

from datetime import date
from typing import Protocol

from meetmind.common.models import Page
from meetmind.modules.task.task_model import Task


class TaskRepository(Protocol):
    async def list_for(self, meeting_id: str) -> list[Task]: ...

    async def replace(self, meeting_id: str, tasks: list[Task]) -> None:
        """Makes these the tasks of the meeting. Those already known keep whether they are done."""
        ...

    async def get(self, task_id: str) -> Task | None: ...

    async def set_done(self, task_id: str, is_done: bool) -> None: ...

    async def find(self, user_id: str, only_mine: bool, is_done: bool, page: int, page_size: int) -> Page:
        """ListedTask items of the meetings the user is in: their own first, then by due date."""
        ...

    async def claim_due(self, first: date, last: date) -> list[Task]:
        """Open tasks with an owner, due in that range, that nobody was reminded of. Each is returned only once."""
        ...
