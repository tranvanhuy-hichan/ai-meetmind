from __future__ import annotations

from typing import Protocol

from meetmind.modules.auth.models.auth import VerifiedIdentity


class IdentityVerifier(Protocol):
    async def verify(self, credential: str) -> VerifiedIdentity:
        ...
