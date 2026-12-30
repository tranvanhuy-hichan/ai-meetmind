from __future__ import annotations

from meetmind.modules.auth.auth_model import User
from meetmind.modules.guest.guest_model import is_guest


def user_view(user: User) -> dict:
    if is_guest(user.email):
        return {"id": user.id, "email": "", "name": user.name, "is_guest": True}
    return {"id": user.id, "email": user.email, "name": user.name, "is_guest": False}
