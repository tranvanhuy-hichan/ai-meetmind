from __future__ import annotations

from fastapi import APIRouter

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.app.security import create_token
from meetmind.common.errors import Invalid
from meetmind.modules.auth.schemas.auth import CodeRequest, GoogleBody, ProfileBody, VerifyBody, user_view


router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/request-code")
async def request_code(body: CodeRequest, c: AppContainer) -> dict:
    code = await c.auth.request_code(body.email)
    return {"sent": True, "dev_code": code if c.shows_dev_codes else None}


@router.post("/auth/verify")
async def verify(body: VerifyBody, c: AppContainer) -> dict:
    user = await c.auth.verify(body.email, body.code, body.name)
    s = c.settings
    return {"token": create_token(user.id, s.jwt_secret, s.jwt_ttl_hours), "user": user_view(user)}


@router.post("/auth/google")
async def google_sign_in(body: GoogleBody, c: AppContainer) -> dict:
    if c.identity is None:
        raise Invalid("Đăng nhập bằng Google chưa được cấu hình")
    user = await c.auth.sign_in_with_identity(await c.identity.verify(body.credential))
    s = c.settings
    return {"token": create_token(user.id, s.jwt_secret, s.jwt_ttl_hours), "user": user_view(user)}


@router.get("/me")
async def me(user: CurrentUser) -> dict:
    return user_view(user)


@router.patch("/me")
async def update_me(body: ProfileBody, user: CurrentUser, c: AppContainer) -> dict:
    await c.user_repository.update_user_name(user.id, body.name.strip())
    user.name = body.name.strip()
    return user_view(user)
