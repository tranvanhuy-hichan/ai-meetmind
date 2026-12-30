from __future__ import annotations

from meetmind.modules.auth.models.auth import User
from meetmind.modules.guest.models.guest import is_guest


def user_view(user: User) -> dict:
    if is_guest(user.email):
        return {"id": user.id, "email": "", "name": user.name, "is_guest": True}
    return {"id": user.id, "email": user.email, "name": user.name, "is_guest": False}
