from __future__ import annotations

from typing import Protocol

from meetmind.modules.auth.auth_model import VerifiedIdentity


class IdentityVerifier(Protocol):
    async def verify(self, credential: str) -> VerifiedIdentity:
        """Checks a credential from the identity provider; raises Invalid if it is not acceptable."""
        ...
