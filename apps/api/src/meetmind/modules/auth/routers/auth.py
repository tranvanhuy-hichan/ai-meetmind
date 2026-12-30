from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.container import Container
from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.app.security import create_token
from meetmind.common.errors import Invalid
from meetmind.modules.auth.models.auth import User
from meetmind.modules.auth.schemas.auth import CodeRequest, GoogleBody, ProfileBody, VerifyBody, user_view

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/request-code")
async def request_code(body: CodeRequest, c: AppContainer) -> dict:
    code = await c.auth.request_code(body.email)

    dev_code = None
    if c.shows_dev_codes:
        dev_code = code
    return {"sent": True, "dev_code": dev_code}


@router.post("/auth/verify")
async def verify(body: VerifyBody, c: AppContainer) -> dict:
    user = await c.auth.verify(body.email, body.code, body.name)
    return _signed_in_view(user, c)


@router.post("/auth/google")
async def google_sign_in(body: GoogleBody, c: AppContainer) -> dict:
    if c.identity is None:
        raise Invalid("Đăng nhập bằng Google chưa được cấu hình")
    identity = await c.identity.verify(body.credential)
    user = await c.auth.sign_in_with_identity(identity)
    return _signed_in_view(user, c)


@router.get("/me")
async def me(user: CurrentUser) -> dict:
    return user_view(user)


@router.patch("/me")
async def update_me(body: ProfileBody, user: CurrentUser, c: AppContainer) -> dict:
    new_name = body.name.strip()
    await c.user_repository.update_user_name(user.id, new_name)
    user.name = new_name
    return user_view(user)


def _signed_in_view(user: User, c: Container) -> dict:
    token = create_token(user.id, c.settings.jwt_secret, c.settings.jwt_ttl_hours)
    return {"token": token, "user": user_view(user)}
