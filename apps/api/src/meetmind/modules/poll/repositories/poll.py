from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id, utc_now
from meetmind.modules.poll.models.poll import Poll


class PollRow(Base):
    __tablename__ = "polls"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    question: Mapped[str] = mapped_column(String(300))
    options: Mapped[list] = mapped_column(JSON)
    is_multiple: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)


class PollVoteRow(Base):
    __tablename__ = "poll_votes"
    poll_id: Mapped[str] = mapped_column(ForeignKey("polls.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    option_idx: Mapped[int] = mapped_column(Integer, primary_key=True)


def poll_from_row(row: PollRow, votes: list[int], voter_count: int = 0) -> Poll:
    return Poll(
        id=row.id,
        meeting_id=row.meeting_id,
        question=row.question,
        options=row.options,
        is_multiple=row.is_multiple,
        created_at=row.created_at,
        closed_at=row.closed_at,
        revision=row.revision,
        votes=votes,
        voter_count=voter_count,
    )


class PollRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, question: str, options: list[str], is_multiple: bool) -> Poll:
        row = PollRow(meeting_id=meeting_id, question=question, options=options, is_multiple=is_multiple)
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return poll_from_row(row, [0] * len(options))

    async def get(self, poll_id: str) -> Poll | None:
        async with self._session() as s:
            row = await s.get(PollRow, poll_id)
            return await self._count(s, row) if row else None

    async def list_for(self, meeting_id: str) -> list[Poll]:
        stmt = select(PollRow).where(PollRow.meeting_id == meeting_id).order_by(PollRow.created_at.desc())
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
            return [await self._count(s, row) for row in rows]

    async def choices(self, meeting_id: str, user_id: str) -> dict[str, list[int]]:
        stmt = (
            select(PollVoteRow.poll_id, PollVoteRow.option_idx)
            .join(PollRow, PollRow.id == PollVoteRow.poll_id)
            .where(PollRow.meeting_id == meeting_id, PollVoteRow.user_id == user_id)
            .order_by(PollVoteRow.option_idx)
        )
        chosen: dict[str, list[int]] = {}
        async with self._session() as s:
            for poll_id, option_idx in (await s.execute(stmt)).all():
                chosen.setdefault(poll_id, []).append(option_idx)
        return chosen

    async def vote(self, poll_id: str, user_id: str, choices: list[int]) -> Poll | None:
        async with self._session() as s:
            if not await self._bump_revision(s, poll_id):
                return None
            await s.execute(delete(PollVoteRow).where(PollVoteRow.poll_id == poll_id, PollVoteRow.user_id == user_id))
            s.add_all(PollVoteRow(poll_id=poll_id, user_id=user_id, option_idx=idx) for idx in choices)
            await s.flush()
            poll = await self._count(s, await s.get(PollRow, poll_id))
            await s.commit()
        return poll

    async def close(self, poll_id: str) -> Poll | None:
        async with self._session() as s:
            statement = (
                update(PollRow)
                .where(PollRow.id == poll_id, PollRow.closed_at.is_(None))
                .values(revision=PollRow.revision + 1, closed_at=utc_now())
            )
            if (await s.execute(statement)).rowcount != 1:
                return None
            poll = await self._count(s, await s.get(PollRow, poll_id))
            await s.commit()
        return poll

    @staticmethod
    async def _bump_revision(s: AsyncSession, poll_id: str) -> bool:
        statement = (
            update(PollRow)
            .where(PollRow.id == poll_id, PollRow.closed_at.is_(None))
            .values(revision=PollRow.revision + 1)
        )
        return (await s.execute(statement)).rowcount == 1

    @staticmethod
    async def _count(s: AsyncSession, row: PollRow) -> Poll:
        by_option = select(PollVoteRow.option_idx, func.count()).where(PollVoteRow.poll_id == row.id)
        totals = dict((await s.execute(by_option.group_by(PollVoteRow.option_idx))).tuples().all())
        voters = select(func.count(func.distinct(PollVoteRow.user_id))).where(PollVoteRow.poll_id == row.id)
        votes = [totals.get(idx, 0) for idx in range(len(row.options))]
        return poll_from_row(row, votes, (await s.execute(voters)).scalar_one())
