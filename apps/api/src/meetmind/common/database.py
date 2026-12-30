from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase, MappedAsDataclass


# Class kế thừa Base vừa là bảng trong database, vừa là dataclass để code dùng.
class Base(MappedAsDataclass, DeclarativeBase):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex[:12]
