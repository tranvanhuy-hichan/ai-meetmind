from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class OrgRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"

    @property
    def can_manage(self) -> bool:
        return self in (OrgRole.OWNER, OrgRole.ADMIN)


@dataclass
class Organization:
    id: str
    name: str
    created_at: datetime | None = None


@dataclass
class OrgMember:
    org_id: str
    user_id: str
    role: str
    name: str = ""
    email: str = ""


@dataclass
class Invitation:
    """An invitation sent to an email address that has not signed in yet.

    meeting_id None: invitation to the organization (with org role `role`).
    meeting_id set: invitation to that meeting only (the person joins as a guest member)."""

    id: str
    email: str
    org_id: str
    invited_by: str
    role: str = "member"
    meeting_id: str | None = None
    created_at: datetime | None = None
    accepted_at: datetime | None = None


@dataclass
class InviteResult:
    added: list[str] = field(default_factory=list)  # already had an account: access granted now
    invited: list[str] = field(default_factory=list)  # no account yet: access waits for their first sign-in
    skipped: list[str] = field(default_factory=list)  # already in
    email_failed: list[str] = field(default_factory=list)
