from __future__ import annotations

import time

import jwt


def create_token(user_id: str, secret: str, ttl_hours: int, guest_of: str | None = None) -> str:
    claims = {"sub": user_id, "exp": int(time.time()) + ttl_hours * 3600}
    if guest_of is not None:
        claims["meet"] = guest_of
    return jwt.encode(claims, secret, algorithm="HS256")


def decode_access(token: str, secret: str) -> tuple[str, str | None]:
    """The user id and, for a guest, the one meeting they were let into. Raises jwt.PyJWTError."""
    claims = jwt.decode(token, secret, algorithms=["HS256"])
    return claims["sub"], claims.get("meet")
