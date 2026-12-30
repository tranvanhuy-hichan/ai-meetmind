from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id, utc_now
from meetmind.modules.poll.models.poll import Poll, PollVote


class PollRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, question: str, options: list[str], is_multiple: bool) -> Poll:
        poll = Poll(id=new_id(), meeting_id=meeting_id, question=question, options=options, is_multiple=is_multiple)
        async with self._session() as session:
            session.add(poll)
            await session.commit()
        poll.votes = [0] * len(options)
        poll.voter_count = 0
        return poll

    async def get(self, poll_id: str) -> Poll | None:
        async with self._session() as session:
            poll = await session.get(Poll, poll_id)
            if poll is None:
                return None
            counted_poll = await self._count(session, poll)
        return counted_poll

    async def list_for(self, meeting_id: str) -> list[Poll]:
        statement = select(Poll).where(Poll.meeting_id == meeting_id).order_by(Poll.created_at.desc())
        async with self._session() as session:
            result = await session.execute(statement)
            polls = result.scalars().all()
            counted_polls = []
            for poll in polls:
                counted_poll = await self._count(session, poll)
                counted_polls.append(counted_poll)
        return counted_polls

    async def choices(self, meeting_id: str, user_id: str) -> dict[str, list[int]]:
        statement = (
            select(PollVote.poll_id, PollVote.option_idx)
            .join(Poll, Poll.id == PollVote.poll_id)
            .where(Poll.meeting_id == meeting_id, PollVote.user_id == user_id)
            .order_by(PollVote.option_idx)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            rows = result.all()

        chosen: dict[str, list[int]] = {}
        for poll_id, option_idx in rows:
            if poll_id not in chosen:
                chosen[poll_id] = []
            chosen[poll_id].append(option_idx)
        return chosen

    async def vote(self, poll_id: str, user_id: str, choices: list[int]) -> Poll | None:
        delete_old_votes = delete(PollVote).where(PollVote.poll_id == poll_id, PollVote.user_id == user_id)
        new_votes = [PollVote(poll_id=poll_id, user_id=user_id, option_idx=option_idx) for option_idx in choices]
        async with self._session() as session:
            is_open = await self._bump_revision(session, poll_id)
            if not is_open:
                return None
            await session.execute(delete_old_votes)
            session.add_all(new_votes)
            await session.flush()
            poll = await session.get(Poll, poll_id)
            counted_poll = await self._count(session, poll)
            await session.commit()
        return counted_poll

    async def close(self, poll_id: str) -> Poll | None:
        async with self._session() as session:
            statement = (
                update(Poll)
                .where(Poll.id == poll_id, Poll.closed_at.is_(None))
                .values(revision=Poll.revision + 1, closed_at=utc_now())
            )
            result = await session.execute(statement)
            if result.rowcount != 1:
                return None
            poll = await session.get(Poll, poll_id)
            counted_poll = await self._count(session, poll)
            await session.commit()
        return counted_poll

    @staticmethod
    async def _bump_revision(session: AsyncSession, poll_id: str) -> bool:
        statement = (
            update(Poll)
            .where(Poll.id == poll_id, Poll.closed_at.is_(None))
            .values(revision=Poll.revision + 1)
        )
        result = await session.execute(statement)
        return result.rowcount == 1

    @staticmethod
    async def _count(session: AsyncSession, poll: Poll) -> Poll:
        votes_by_option = (
            select(PollVote.option_idx, func.count())
            .where(PollVote.poll_id == poll.id)
            .group_by(PollVote.option_idx)
        )
        voters = select(func.count(func.distinct(PollVote.user_id))).where(PollVote.poll_id == poll.id)

        option_result = await session.execute(votes_by_option)
        totals = dict(option_result.tuples().all())
        poll.votes = [totals.get(option_idx, 0) for option_idx in range(len(poll.options))]

        voter_result = await session.execute(voters)
        poll.voter_count = voter_result.scalar_one()
        return poll
