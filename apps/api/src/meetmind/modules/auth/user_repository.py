"""Users and their sign-in codes."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, delete, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, save, to_model as _to, update_where
from meetmind.modules.auth.auth_model import LoginCode, User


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


class SqlUserRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # users
    async def create_user(self, email: str, name: str) -> User:
        row = await save(self._session, UserRow(email=email.lower(), name=name))
        return _to(User, row)

    async def update_user(self, user_id: str, **fields_: Any) -> None:
        await update_where(self._session, UserRow, [UserRow.id == user_id], fields_)

    # sign-in codes (one per email: asking again replaces the previous one)
    async def save_login_code(self, code: LoginCode) -> None:
        async with self._session() as s:
            await s.merge(LoginCodeRow(**{f.name: getattr(code, f.name) for f in fields(LoginCode)}))
            await s.commit()

    async def get_login_code(self, email: str) -> LoginCode | None:
        async with self._session() as s:
            row = await s.get(LoginCodeRow, email)
        return _to(LoginCode, row) if row else None

    async def bump_login_attempts(self, email: str) -> None:
        async with self._session() as s:
            await s.execute(update(LoginCodeRow).where(LoginCodeRow.email == email).values(attempts=LoginCodeRow.attempts + 1))
            await s.commit()

    async def delete_login_code(self, email: str) -> None:
        async with self._session() as s:
            await s.execute(delete(LoginCodeRow).where(LoginCodeRow.email == email))
            await s.commit()
