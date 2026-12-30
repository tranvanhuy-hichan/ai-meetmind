"""What every repository needs: the declarative base and the small things repeated around it."""
from __future__ import annotations

import uuid
from dataclasses import fields
from datetime import datetime, timezone
from typing import Any, TypeVar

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


async def save(session: async_sessionmaker[AsyncSession], row: Any) -> None:
    """Inserts one new row."""
    async with session() as s:
        s.add(row)
        await s.commit()
