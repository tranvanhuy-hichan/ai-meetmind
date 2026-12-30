from __future__ import annotations

from datetime import date

from sqlalchemy import Select, case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import utc_now
from meetmind.common.models import Page
from meetmind.modules.meeting.models.meeting import Meeting, Participant
from meetmind.modules.task.models.task import ListedTask, Task


class TaskRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def list_for(self, meeting_id: str) -> list[Task]:
        statement = select(Task).where(Task.meeting_id == meeting_id).order_by(Task.position)
        async with self._session() as session:
            result = await session.execute(statement)
            tasks = result.scalars().all()
        return list(tasks)

    # Ghi lại danh sách công việc của một phiên: thêm mới, sửa cái đã có, xóa cái không còn.
    async def replace(self, meeting_id: str, tasks: list[Task]) -> None:
        async with self._session() as session:
            saved_tasks = await self._load_by_id(session, meeting_id)

            for task in tasks:
                saved_task = saved_tasks.get(task.id)
                if saved_task is None:
                    session.add(task)
                else:
                    _copy_content(task, saved_task)

            kept_ids = [task.id for task in tasks]
            for saved_id, saved_task in saved_tasks.items():
                if saved_id not in kept_ids:
                    await session.delete(saved_task)

            await session.commit()

    async def _load_by_id(self, session: AsyncSession, meeting_id: str) -> dict[str, Task]:
        statement = select(Task).where(Task.meeting_id == meeting_id)
        result = await session.execute(statement)

        tasks_by_id = {}
        for task in result.scalars().all():
            tasks_by_id[task.id] = task
        return tasks_by_id

    async def get(self, task_id: str) -> Task | None:
        async with self._session() as session:
            task = await session.get(Task, task_id)
        return task

    async def set_done(self, task_id: str, is_done: bool) -> None:
        done_at = None
        if is_done:
            done_at = utc_now()
        statement = update(Task).where(Task.id == task_id).values(is_done=is_done, done_at=done_at)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def find(self, user_id: str, only_mine: bool, is_done: bool, page: int, page_size: int) -> Page:
        query = self._tasks_visible_to(user_id, only_mine, is_done)
        total = await self._count(query)
        listed_tasks = await self._load_page(query, user_id, is_done, page, page_size)
        return Page(listed_tasks, total)

    # Công việc thuộc các phiên mà người này có tham gia.
    def _tasks_visible_to(self, user_id: str, only_mine: bool, is_done: bool) -> Select:
        query = select(Task, Meeting.title, Participant.role)
        query = query.join(Meeting, Meeting.id == Task.meeting_id)
        query = query.join(Participant, Participant.meeting_id == Task.meeting_id)
        query = query.where(Participant.user_id == user_id)
        query = query.where(Task.is_done.is_(is_done))
        if only_mine:
            query = query.where(Task.owner_id == user_id)
        return query

    async def _count(self, query: Select) -> int:
        statement = select(func.count()).select_from(query.subquery())
        async with self._session() as session:
            result = await session.execute(statement)
        return result.scalar_one()

    async def _load_page(
        self, query: Select, user_id: str, is_done: bool, page: int, page_size: int
    ) -> list[ListedTask]:
        order = _list_order(user_id, is_done)
        skipped = (page - 1) * page_size
        statement = query.order_by(*order).offset(skipped).limit(page_size)

        async with self._session() as session:
            result = await session.execute(statement)
            rows = result.all()

        listed_tasks = []
        for task, meeting_title, role in rows:
            listed_tasks.append(ListedTask(task, meeting_title, role))
        return listed_tasks

    # Lấy các công việc sắp đến hạn để gửi mail nhắc. Mỗi công việc chỉ một process lấy được.
    async def claim_due(self, first: date, last: date) -> list[Task]:
        statement = select(Task).where(
            *_not_yet_reminded(),
            Task.due_on >= first,
            Task.due_on <= last,
        )

        claimed_tasks = []
        async with self._session() as session:
            result = await session.execute(statement)
            for task in result.scalars().all():
                is_claimed = await self._claim(session, task.id)
                if is_claimed:
                    claimed_tasks.append(task)
            await session.commit()
        return claimed_tasks

    # Chỉ đánh dấu được khi chưa ai đánh dấu trước.
    async def _claim(self, session: AsyncSession, task_id: str) -> bool:
        statement = update(Task).where(Task.id == task_id, *_not_yet_reminded())
        statement = statement.values(reminded_at=utc_now())
        result = await session.execute(statement)
        return result.rowcount == 1


def _not_yet_reminded() -> list:
    return [Task.is_done.is_(False), Task.reminded_at.is_(None), Task.owner_id.is_not(None)]


def _copy_content(source: Task, target: Task) -> None:
    # Đổi hạn hoặc đổi người phụ trách thì phải nhắc lại.
    if target.due_on != source.due_on or target.owner_id != source.owner_id:
        target.reminded_at = None
    target.task = source.task
    target.owner = source.owner
    target.owner_id = source.owner_id
    target.due_date = source.due_date
    target.due_on = source.due_on
    target.position = source.position


# Việc đã xong: mới xong đứng trước.
# Việc chưa xong: của tôi trước, có hạn trước, hạn gần trước.
def _list_order(user_id: str, is_done: bool) -> list:
    if is_done:
        return [Task.done_at.desc(), Task.position]

    mine_first = case((Task.owner_id == user_id, 0), else_=1)
    dated_first = case((Task.due_on.is_(None), 1), else_=0)
    return [mine_first, dated_first, Task.due_on, Meeting.created_at.desc(), Task.position]
