from __future__ import annotations

from meetmind.modules.organization.models.organization import InviteResult


def invite_view(result: InviteResult) -> dict:
    return {
        "added": result.added,
        "invited": result.invited,
        "skipped": result.skipped,
        "email_failed": result.email_failed,
    }
