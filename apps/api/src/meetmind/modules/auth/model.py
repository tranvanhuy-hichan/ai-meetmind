from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class User:
    id: str
    email: str
    name: str


@dataclass
class LoginCode:
    email: str
    code_hash: str
    expires_at: datetime
    created_at: datetime
    attempts: int = 0


@dataclass
class VerifiedIdentity:
    """Who an external identity provider says the person is. `email` is always verified by the provider."""

    email: str
    name: str = ""
