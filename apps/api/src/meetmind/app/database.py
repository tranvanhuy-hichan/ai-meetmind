"""The one database behind every repository: its connection, and the schema made when the API starts."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from meetmind.app.migrations import add_missing_columns, fill_search_text
from meetmind.common.database import Base

# imported so that every table is known to Base before the schema is made
from meetmind.modules.auth import repository as user_repository
from meetmind.modules.chat import repository as chat_repository
from meetmind.modules.document import repository as document_repository
from meetmind.modules.guest import repository as guest_repository
from meetmind.modules.live.repositories import transcript as transcript_repository
from meetmind.modules.meeting.repositories import meeting as meeting_repository
from meetmind.modules.minutes.repositories import minutes as minutes_repository
from meetmind.modules.organization.repositories import organization as organization_repository
from meetmind.modules.poll import repository as poll_repository
from meetmind.modules.question import repository as question_repository
from meetmind.modules.recording import repository as recording_repository
from meetmind.modules.task import repository as task_repository

_SCHEMA_LOCK = 7_304_991  # any number that nothing else in this database uses


class Database:
    def __init__(self, url: str):
        self._engine = create_async_engine(url)
        self._session: async_sessionmaker[AsyncSession] = async_sessionmaker(self._engine, expire_on_commit=False)

    @property
    def session(self) -> async_sessionmaker[AsyncSession]:
        """What every repository is built with."""
        return self._session

    async def create_schema(self) -> None:
        async with self._engine.begin() as conn:
            if conn.dialect.name == "postgresql":
                # several API processes start together; the second waits and then finds everything in place
                await conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _SCHEMA_LOCK})
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(add_missing_columns)
            await conn.run_sync(fill_search_text)

    async def drop_schema(self) -> None:
        """Removes every table. For tests and local resets only."""
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    async def dispose(self) -> None:
        await self._engine.dispose()
