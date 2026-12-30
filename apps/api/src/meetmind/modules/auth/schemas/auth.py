from __future__ import annotations

from pydantic import BaseModel, Field

from meetmind.modules.auth.models.auth import User
from meetmind.modules.guest.models.guest import is_guest


class CodeRequest(BaseModel):
    email: str = Field(max_length=255)


class VerifyBody(BaseModel):
    email: str = Field(max_length=255)
    code: str = Field(max_length=12)
    name: str | None = Field(None, max_length=120)


class GoogleBody(BaseModel):
    credential: str = Field(max_length=4096)


class ProfileBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def user_view(user: User) -> dict:
    if is_guest(user.email):
        return {"id": user.id, "email": "", "name": user.name, "is_guest": True}
    return {"id": user.id, "email": user.email, "name": user.name, "is_guest": False}
