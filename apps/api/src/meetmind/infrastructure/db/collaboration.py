"""Tables and queries for what people do together in a meeting: chat and polls."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.domain.models import ChatMessage, Poll
from meetmind.infrastructure.db.sql import Base, _id, _now, _to


class ChatMessageRow(Base):
    __tablename__ = "chat_messages"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PollRow(Base):
    __tablename__ = "polls"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    question: Mapped[str] = mapped_column(String(300))
    options: Mapped[list] = mapped_column(JSON)
    is_multiple: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0)


class PollVoteRow(Base):
    __tablename__ = "poll_votes"
    poll_id: Mapped[str] = mapped_column(ForeignKey("polls.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    option_idx: Mapped[int] = mapped_column(Integer, primary_key=True)


class SqlChatStore:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, user_id: str, name: str, text: str) -> ChatMessage:
        row = ChatMessageRow(meeting_id=meeting_id, user_id=user_id, name=name, text=text)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return _to(ChatMessage, row)

    async def latest(self, meeting_id: str, limit: int) -> list[ChatMessage]:
        stmt = (
            select(ChatMessageRow)
            .where(ChatMessageRow.meeting_id == meeting_id)
            .order_by(ChatMessageRow.created_at.desc())
            .limit(limit)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [_to(ChatMessage, row) for row in reversed(rows)]


class SqlPollStore:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, question: str, options: list[str], is_multiple: bool) -> Poll:
        row = PollRow(meeting_id=meeting_id, question=question, options=options, is_multiple=is_multiple)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return _to(Poll, row, votes=[0] * len(options))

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
            if not await self._change_open_poll(s, poll_id):
                return None
            await s.execute(delete(PollVoteRow).where(PollVoteRow.poll_id == poll_id, PollVoteRow.user_id == user_id))
            s.add_all(PollVoteRow(poll_id=poll_id, user_id=user_id, option_idx=idx) for idx in choices)
            await s.flush()
            poll = await self._count(s, await s.get(PollRow, poll_id))
            await s.commit()
        return poll

    async def close(self, poll_id: str) -> Poll | None:
        async with self._session() as s:
            if not await self._change_open_poll(s, poll_id, closed_at=_now()):
                return None
            poll = await self._count(s, await s.get(PollRow, poll_id))
            await s.commit()
        return poll

    @staticmethod
    async def _change_open_poll(s: AsyncSession, poll_id: str, **values) -> bool:
        """The update also locks the poll, so votes that arrive together are counted one after the other."""
        stmt = (
            update(PollRow)
            .where(PollRow.id == poll_id, PollRow.closed_at.is_(None))
            .values(revision=PollRow.revision + 1, **values)
        )
        return (await s.execute(stmt)).rowcount == 1

    @staticmethod
    async def _count(s: AsyncSession, row: PollRow) -> Poll:
        by_option = select(PollVoteRow.option_idx, func.count()).where(PollVoteRow.poll_id == row.id)
        totals = dict((await s.execute(by_option.group_by(PollVoteRow.option_idx))).tuples().all())
        voters = select(func.count(func.distinct(PollVoteRow.user_id))).where(PollVoteRow.poll_id == row.id)
        votes = [totals.get(idx, 0) for idx in range(len(row.options))]
        return _to(Poll, row, votes=votes, voter_count=(await s.execute(voters)).scalar_one())
