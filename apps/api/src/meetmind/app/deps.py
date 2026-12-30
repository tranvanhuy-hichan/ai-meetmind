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
    try:
        user_id, guest_of = decode_access(creds.credentials, container.settings.jwt_secret)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn") from None
    if guest_of is not None and not await is_open_to_guest(container, guest_of, request.method, request.url.path):
        raise HTTPException(status_code=403, detail="Khách không dùng được phần này")
    user = await container.organization_repository.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Tài khoản không tồn tại")
    return user


# short names for what nearly every route asks for
CurrentUser = Annotated[User, Depends(current_user)]
AppContainer = Annotated[Container, Depends(get_container)]
