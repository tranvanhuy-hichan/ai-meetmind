from __future__ import annotations

from pydantic import BaseModel, Field

from meetmind.modules.organization.models.organization import InviteResult


class CreateOrg(BaseModel):
    name: str = Field(max_length=120)


class InviteBody(BaseModel):
    emails: list[str] = Field(max_length=200)
    role: str = "member"


class RenameBody(BaseModel):
    name: str = Field(max_length=120)


class RoleBody(BaseModel):
    role: str


def invite_view(result: InviteResult) -> dict:
    return {
        "added": result.added,
        "invited": result.invited,
        "skipped": result.skipped,
        "email_failed": result.email_failed,
    }
