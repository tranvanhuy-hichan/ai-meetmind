from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from meetmind.app.container import Container
from meetmind.app.guest_access import is_open_to_guest
from meetmind.app.security import decode_access
from meetmind.modules.auth.models.auth import User

_bearer = HTTPBearer(auto_error=False)


def get_container(request: Request) -> Container:
    return request.app.state.container


async def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    container: Container = Depends(get_container),
) -> User:
    if creds is None:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")

    user_id, guest_of = _read_token(creds.credentials, container.settings.jwt_secret)
    if guest_of is not None:
        await _check_guest_access(container, guest_of, request)

    user = await container.organization_repository.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại")
    return user


def _read_token(token: str, secret: str) -> tuple[str, str | None]:
    try:
        return decode_access(token, secret)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn") from None


async def _check_guest_access(container: Container, meeting_id: str, request: Request) -> None:
    is_allowed = await is_open_to_guest(container, meeting_id, request.method, request.url.path)
    if not is_allowed:
        raise HTTPException(status_code=403, detail="Khách không dùng được phần này")


# short names for what nearly every route asks for
CurrentUser = Annotated[User, Depends(current_user)]
AppContainer = Annotated[Container, Depends(get_container)]
