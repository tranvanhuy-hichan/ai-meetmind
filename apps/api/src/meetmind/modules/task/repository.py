"""Table and queries for the tasks that come out of the minutes."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, to_model as _to, utc_now as _now
from meetmind.common.models import Page
from meetmind.modules.meeting.repositories.meeting import MeetingRow, ParticipantRow
from meetmind.modules.task.model import ListedTask, Task


class TaskRow(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    task: Mapped[str] = mapped_column(Text)
    owner: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    due_date: Mapped[str] = mapped_column(Text, default="")
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TaskRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def list_for(self, meeting_id: str) -> list[Task]:
        stmt = select(TaskRow).where(TaskRow.meeting_id == meeting_id).order_by(TaskRow.position)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [_to(Task, row) for row in rows]

    async def replace(self, meeting_id: str, tasks: list[Task]) -> None:
        """Makes these the tasks of the meeting. Those already known keep whether they are done."""
        async with self._session() as s:
            rows = (await s.execute(select(TaskRow).where(TaskRow.meeting_id == meeting_id))).scalars().all()
            known = {row.id: row for row in rows}
            for task in tasks:
                row = known.pop(task.id, None)
                if row is None:
                    s.add(_new_row(task))
                else:
                    _rewrite(row, task)
            if known:
                await s.execute(delete(TaskRow).where(TaskRow.id.in_(list(known))))
            await s.commit()

    async def get(self, task_id: str) -> Task | None:
        async with self._session() as s:
            row = await s.get(TaskRow, task_id)
        return _to(Task, row) if row else None

    async def set_done(self, task_id: str, is_done: bool) -> None:
        values = {"is_done": is_done, "done_at": _now() if is_done else None}
        async with self._session() as s:
            await s.execute(update(TaskRow).where(TaskRow.id == task_id).values(**values))
            await s.commit()

    async def find(self, user_id: str, only_mine: bool, is_done: bool, page: int, page_size: int) -> Page:
        """ListedTask items of the meetings the user is in: their own first, then by due date."""
        conditions = [ParticipantRow.user_id == user_id, TaskRow.is_done.is_(is_done)]
        if only_mine:
            conditions.append(TaskRow.owner_id == user_id)
        found = (
            select(TaskRow, MeetingRow.title, ParticipantRow.role)
            .join(MeetingRow, MeetingRow.id == TaskRow.meeting_id)
            .join(ParticipantRow, ParticipantRow.meeting_id == TaskRow.meeting_id)
            .where(*conditions)
        )
        mine_first = case((TaskRow.owner_id == user_id, 0), else_=1)
        dated_first = case((TaskRow.due_on.is_(None), 1), else_=0)
        order = [mine_first, dated_first, TaskRow.due_on, MeetingRow.created_at.desc(), TaskRow.position]
        if is_done:
            order = [TaskRow.done_at.desc(), TaskRow.position]
        listing = found.order_by(*order).limit(page_size).offset((page - 1) * page_size)
        async with self._session() as s:
            total = (await s.execute(select(func.count()).select_from(found.subquery()))).scalar_one()
            rows = (await s.execute(listing)).all()
        return Page([ListedTask(_to(Task, row), title, role) for row, title, role in rows], total)

    async def claim_due(self, first: date, last: date) -> list[Task]:
        """Open tasks with an owner, due in that range, that nobody was reminded of. Each is returned only once."""
        is_waiting = [TaskRow.is_done.is_(False), TaskRow.reminded_at.is_(None), TaskRow.owner_id.is_not(None)]
        claimed = []
        async with self._session() as s:
            due = select(TaskRow).where(*is_waiting, TaskRow.due_on >= first, TaskRow.due_on <= last)
            for row in (await s.execute(due)).scalars().all():
                # the condition is checked again by the update, so only one process wins each task
                won = await s.execute(update(TaskRow).where(TaskRow.id == row.id, *is_waiting).values(reminded_at=_now()))
                if won.rowcount == 1:
                    claimed.append(_to(Task, row))
            await s.commit()
        return claimed


def _new_row(task: Task) -> TaskRow:
    return TaskRow(
        id=task.id, meeting_id=task.meeting_id, task=task.task, owner=task.owner, owner_id=task.owner_id,
        due_date=task.due_date, due_on=task.due_on, position=task.position,
    )


def _rewrite(row: TaskRow, task: Task) -> None:
    if row.due_on != task.due_on or row.owner_id != task.owner_id:
        row.reminded_at = None  # another day or another person: worth another reminder
    row.task, row.owner, row.owner_id = task.task, task.owner, task.owner_id
    row.due_date, row.due_on, row.position = task.due_date, task.due_on, task.position
