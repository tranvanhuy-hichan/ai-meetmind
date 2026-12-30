from __future__ import annotations

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id
from meetmind.modules.auth.models.auth import LoginCode, User


class UserRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def create_user(self, email: str, name: str) -> User:
        user = User(id=new_id(), email=email.lower(), name=name)
        async with self._session() as session:
            session.add(user)
            await session.commit()
        return user

    async def update_user_name(self, user_id: str, name: str) -> None:
        statement = update(User).where(User.id == user_id).values(name=name)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    # sign-in codes (one per email: asking again replaces the previous one)
    async def save_login_code(self, code: LoginCode) -> None:
        async with self._session() as session:
            await session.merge(code)
            await session.commit()

    async def get_login_code(self, email: str) -> LoginCode | None:
        async with self._session() as session:
            login_code = await session.get(LoginCode, email)
        return login_code

    async def bump_login_attempts(self, email: str) -> None:
        statement = update(LoginCode).where(LoginCode.email == email).values(attempts=LoginCode.attempts + 1)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete_login_code(self, email: str) -> None:
        statement = delete(LoginCode).where(LoginCode.email == email)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()
