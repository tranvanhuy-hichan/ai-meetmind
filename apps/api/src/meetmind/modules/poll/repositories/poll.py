from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id, utc_now
from meetmind.modules.poll.models.poll import Poll, PollVote


class PollRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, question: str, options: list[str], is_multiple: bool) -> Poll:
        row = Poll(id=new_id(), meeting_id=meeting_id, question=question, options=options, is_multiple=is_multiple)
        async with self._session() as session:
            session.add(row)
            await session.commit()
        row.votes = [0] * len(options)
        row.voter_count = 0
        return row

    async def get(self, poll_id: str) -> Poll | None:
        async with self._session() as s:
            row = await s.get(Poll, poll_id)
            return await self._count(s, row) if row else None

    async def list_for(self, meeting_id: str) -> list[Poll]:
        stmt = select(Poll).where(Poll.meeting_id == meeting_id).order_by(Poll.created_at.desc())
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
            return [await self._count(s, row) for row in rows]

    async def choices(self, meeting_id: str, user_id: str) -> dict[str, list[int]]:
        stmt = (
            select(PollVote.poll_id, PollVote.option_idx)
            .join(Poll, Poll.id == PollVote.poll_id)
            .where(Poll.meeting_id == meeting_id, PollVote.user_id == user_id)
            .order_by(PollVote.option_idx)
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
            await s.execute(delete(PollVote).where(PollVote.poll_id == poll_id, PollVote.user_id == user_id))
            s.add_all(PollVote(poll_id=poll_id, user_id=user_id, option_idx=idx) for idx in choices)
            await s.flush()
            poll = await self._count(s, await s.get(Poll, poll_id))
            await s.commit()
        return poll

    async def close(self, poll_id: str) -> Poll | None:
        async with self._session() as s:
            statement = (
                update(Poll)
                .where(Poll.id == poll_id, Poll.closed_at.is_(None))
                .values(revision=Poll.revision + 1, closed_at=utc_now())
            )
            if (await s.execute(statement)).rowcount != 1:
                return None
            poll = await self._count(s, await s.get(Poll, poll_id))
            await s.commit()
        return poll

    @staticmethod
    async def _bump_revision(s: AsyncSession, poll_id: str) -> bool:
        statement = (
            update(Poll)
            .where(Poll.id == poll_id, Poll.closed_at.is_(None))
            .values(revision=Poll.revision + 1)
        )
        return (await s.execute(statement)).rowcount == 1

    @staticmethod
    async def _count(s: AsyncSession, row: Poll) -> Poll:
        by_option = select(PollVote.option_idx, func.count()).where(PollVote.poll_id == row.id)
        totals = dict((await s.execute(by_option.group_by(PollVote.option_idx))).tuples().all())
        voters = select(func.count(func.distinct(PollVote.user_id))).where(PollVote.poll_id == row.id)
        votes = [totals.get(idx, 0) for idx in range(len(row.options))]
        row.votes = votes
        row.voter_count = (await s.execute(voters)).scalar_one()
        return row
