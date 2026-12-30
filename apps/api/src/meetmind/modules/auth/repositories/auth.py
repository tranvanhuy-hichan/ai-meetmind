from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, delete, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id
from meetmind.modules.auth.models.auth import LoginCode, User


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))


class LoginCodeRow(Base):
    __tablename__ = "login_codes"
    email: Mapped[str] = mapped_column(String(255), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)


def user_from_row(row: UserRow) -> User:
    return User(
        id=row.id,
        email=row.email,
        name=row.name,
    )


def login_code_from_row(row: LoginCodeRow) -> LoginCode:
    return LoginCode(
        email=row.email,
        code_hash=row.code_hash,
        expires_at=row.expires_at,
        created_at=row.created_at,
        attempts=row.attempts,
    )


class UserRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # users
    async def create_user(self, email: str, name: str) -> User:
        row = UserRow(email=email.lower(), name=name)
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return user_from_row(row)

    async def update_user_name(self, user_id: str, name: str) -> None:
        statement = update(UserRow).where(UserRow.id == user_id).values(name=name)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    # sign-in codes (one per email: asking again replaces the previous one)
    async def save_login_code(self, code: LoginCode) -> None:
        async with self._session() as s:
            await s.merge(LoginCodeRow(email=code.email, code_hash=code.code_hash, expires_at=code.expires_at, created_at=code.created_at, attempts=code.attempts))
            await s.commit()

    async def get_login_code(self, email: str) -> LoginCode | None:
        async with self._session() as s:
            row = await s.get(LoginCodeRow, email)
        return login_code_from_row(row) if row else None

    async def bump_login_attempts(self, email: str) -> None:
        async with self._session() as s:
            await s.execute(update(LoginCodeRow).where(LoginCodeRow.email == email).values(attempts=LoginCodeRow.attempts + 1))
            await s.commit()

    async def delete_login_code(self, email: str) -> None:
        async with self._session() as s:
            await s.execute(delete(LoginCodeRow).where(LoginCodeRow.email == email))
            await s.commit()
