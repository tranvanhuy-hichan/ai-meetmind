"""What every repository needs: the declarative base and the small things repeated around it."""
from __future__ import annotations

import uuid
from dataclasses import fields
from datetime import datetime, timezone
from typing import Any, TypeVar

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

T = TypeVar("T")


class Base(DeclarativeBase):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def to_model(cls: type[T], row: Any, **extra: Any) -> T:
    """Row -> dataclass by matching field names."""
    values = {f.name: getattr(row, f.name) for f in fields(cls) if hasattr(row, f.name)}  # type: ignore[arg-type]
    values.update(extra)
    return cls(**values)


async def save(session: async_sessionmaker[AsyncSession], row: T) -> T:
    """Inserts one new row."""
    async with session() as s:
        s.add(row)
        await s.commit()
    return row


async def update_where(session: async_sessionmaker[AsyncSession], model: Any, where: list, values: dict[str, Any]) -> None:
    """Changes the named columns of the matching rows; nothing to change is not an error."""
    if not values:
        return
    async with session() as s:
        await s.execute(update(model).where(*where).values(**values))
        await s.commit()
