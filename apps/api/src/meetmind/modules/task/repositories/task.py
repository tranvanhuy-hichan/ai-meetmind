from __future__ import annotations

from datetime import date

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import utc_now as _now
from meetmind.common.models import Page
from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.task.models.task import ListedTask, Task


class TaskRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def list_for(self, meeting_id: str) -> list[Task]:
        stmt = select(Task).where(Task.meeting_id == meeting_id).order_by(Task.position)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [row for row in rows]

    async def replace(self, meeting_id: str, tasks: list[Task]) -> None:
        async with self._session() as s:
            rows = (await s.execute(select(Task).where(Task.meeting_id == meeting_id))).scalars().all()
            known = {row.id: row for row in rows}
            for task in tasks:
                row = known.pop(task.id, None)
                if row is None:
                    s.add(_new_row(task))
                else:
                    _rewrite(row, task)
            if known:
                await s.execute(delete(Task).where(Task.id.in_(list(known))))
            await s.commit()

    async def get(self, task_id: str) -> Task | None:
        async with self._session() as s:
            row = await s.get(Task, task_id)
        return row if row else None

    async def set_done(self, task_id: str, is_done: bool) -> None:
        done_at = _now() if is_done else None
        statement = update(Task).where(Task.id == task_id).values(is_done=is_done, done_at=done_at)
        async with self._session() as s:
            await s.execute(statement)
            await s.commit()

    async def find(self, user_id: str, only_mine: bool, is_done: bool, page: int, page_size: int) -> Page:
        conditions = [Participant.user_id == user_id, Task.is_done.is_(is_done)]
        if only_mine:
            conditions.append(Task.owner_id == user_id)
        found = (
            select(Task, Meeting.title, Participant.role)
            .join(Meeting, Meeting.id == Task.meeting_id)
            .join(Participant, Participant.meeting_id == Task.meeting_id)
            .where(*conditions)
        )
        mine_first = case((Task.owner_id == user_id, 0), else_=1)
        dated_first = case((Task.due_on.is_(None), 1), else_=0)
        order = [mine_first, dated_first, Task.due_on, Meeting.created_at.desc(), Task.position]
        if is_done:
            order = [Task.done_at.desc(), Task.position]
        listing = found.order_by(*order).limit(page_size).offset((page - 1) * page_size)
        async with self._session() as s:
            total = (await s.execute(select(func.count()).select_from(found.subquery()))).scalar_one()
            rows = (await s.execute(listing)).all()
        return Page([ListedTask(row, title, role) for row, title, role in rows], total)

    async def claim_due(self, first: date, last: date) -> list[Task]:
        is_waiting = [Task.is_done.is_(False), Task.reminded_at.is_(None), Task.owner_id.is_not(None)]
        claimed = []
        async with self._session() as s:
            due = select(Task).where(*is_waiting, Task.due_on >= first, Task.due_on <= last)
            for row in (await s.execute(due)).scalars().all():
                # the condition is checked again by the update, so only one process wins each task
                won = await s.execute(update(Task).where(Task.id == row.id, *is_waiting).values(reminded_at=_now()))
                if won.rowcount == 1:
                    claimed.append(row)
            await s.commit()
        return claimed


def _new_row(task: Task) -> Task:
    return Task(
        id=task.id, meeting_id=task.meeting_id, task=task.task, owner=task.owner, owner_id=task.owner_id,
        due_date=task.due_date, due_on=task.due_on, position=task.position,
    )


def _rewrite(row: Task, task: Task) -> None:
    if row.due_on != task.due_on or row.owner_id != task.owner_id:
        row.reminded_at = None    # another day or another person: worth another reminder
    row.task, row.owner, row.owner_id = task.task, task.owner, task.owner_id
    row.due_date, row.due_on, row.position = task.due_date, task.due_on, task.position
