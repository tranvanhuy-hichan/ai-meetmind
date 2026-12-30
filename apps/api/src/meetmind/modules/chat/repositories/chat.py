from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id
from meetmind.modules.chat.models.chat import ChatMessage


class ChatRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, user_id: str, name: str, text: str) -> ChatMessage:
        row = ChatMessage(id=new_id(), meeting_id=meeting_id, user_id=user_id, name=name, text=text)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return row

    async def latest(self, meeting_id: str, limit: int) -> list[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.meeting_id == meeting_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [row for row in reversed(rows)]
