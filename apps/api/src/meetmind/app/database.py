from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from meetmind.app.migrations import add_missing_columns, fill_search_text
from meetmind.common.database import Base

# imported so that every table is known to Base before the schema is made
from meetmind.modules.auth.models import auth as auth_tables
from meetmind.modules.chat.models import chat as chat_tables
from meetmind.modules.document.models import document as document_tables
from meetmind.modules.guest.models import guest as guest_tables
from meetmind.modules.live.models import transcript as transcript_tables
from meetmind.modules.meeting.models import meeting as meeting_tables
from meetmind.modules.minutes.models import minutes as minutes_tables
from meetmind.modules.organization.models import organization as organization_tables
from meetmind.modules.poll.models import poll as poll_tables
from meetmind.modules.question.models import question as question_tables
from meetmind.modules.recording.models import recording as recording_tables
from meetmind.modules.task.models import task as task_tables

_SCHEMA_LOCK = 7_304_991    # any number that nothing else in this database uses


class Database:
    def __init__(self, url: str):
        self._engine = create_async_engine(url)
        self._session: async_sessionmaker[AsyncSession] = async_sessionmaker(self._engine, expire_on_commit=False)

    @property
    def session(self) -> async_sessionmaker[AsyncSession]:
        return self._session

    async def create_schema(self) -> None:
        async with self._engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                # several API processes start together; the second waits and then finds everything in place
                await connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _SCHEMA_LOCK})
            await connection.run_sync(Base.metadata.create_all)
            await connection.run_sync(add_missing_columns)
            await connection.run_sync(fill_search_text)

    async def drop_schema(self) -> None:
        async with self._engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)

    async def dispose(self) -> None:
        await self._engine.dispose()
