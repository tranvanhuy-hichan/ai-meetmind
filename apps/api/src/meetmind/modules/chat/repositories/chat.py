from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, utc_now as _now
from meetmind.modules.chat.models.chat import ChatMessage


class ChatMessageRow(Base):
    __tablename__ = "chat_messages"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


def chat_message_from_row(row: ChatMessageRow) -> ChatMessage:
    return ChatMessage(
        id=row.id,
        meeting_id=row.meeting_id,
        user_id=row.user_id,
        name=row.name,
        text=row.text,
        created_at=row.created_at,
    )


class ChatRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def add(self, meeting_id: str, user_id: str, name: str, text: str) -> ChatMessage:
        row = ChatMessageRow(meeting_id=meeting_id, user_id=user_id, name=name, text=text)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return chat_message_from_row(row)

    async def latest(self, meeting_id: str, limit: int) -> list[ChatMessage]:
        stmt = (
            select(ChatMessageRow)
            .where(ChatMessageRow.meeting_id == meeting_id)
            .order_by(ChatMessageRow.created_at.desc())
            .limit(limit)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [chat_message_from_row(row) for row in reversed(rows)]
