from __future__ import annotations

from fastapi import APIRouter, Response

from meetmind.app.deps import AppContainer, CurrentUser
from meetmind.modules.organization.models.organization import Invitation, OrgMember
from meetmind.modules.organization.schemas.organization import CreateOrg, InviteBody, RenameBody, RoleBody, invite_view

router = APIRouter(prefix="/api/orgs", tags=["organizations"])


@router.get("")
async def list_orgs(user: CurrentUser, c: AppContainer) -> list[dict]:
    organizations_with_role = await c.orgs.list_for_user(user.id)

    views = []
    for organization, role in organizations_with_role:
        member_count = await c.orgs.member_count(organization.id)
        view = {
            "id": organization.id,
            "name": organization.name,
            "role": role,
            "created_at": organization.created_at,
            "member_count": member_count,
        }
        views.append(view)
    return views


@router.post("")
async def create_org(body: CreateOrg, user: CurrentUser, c: AppContainer) -> dict:
    organization = await c.orgs.create(user.id, body.name)
    return {
        "id": organization.id,
        "name": organization.name,
        "role": "owner",
        "created_at": organization.created_at,
        "member_count": 1,
    }


@router.get("/{org_id}")
async def get_org(org_id: str, user: CurrentUser, c: AppContainer) -> dict:
    organization, my_membership = await c.orgs.get(org_id, user.id)

    pending_invitations = []
    if my_membership.role in ("owner", "admin"):
        pending_invitations = await c.orgs.pending(org_id, user.id)
    members = await c.orgs.members(org_id, user.id)

    return {
        "id": organization.id,
        "name": organization.name,
        "role": my_membership.role,
        "created_at": organization.created_at,
        "members": [_member_view(member) for member in members],
        "pending": [_pending_view(invitation) for invitation in pending_invitations],
    }


@router.patch("/{org_id}")
async def rename_org(org_id: str, body: RenameBody, user: CurrentUser, c: AppContainer) -> dict:
    organization = await c.orgs.rename(org_id, user.id, body.name)
    return {"id": organization.id, "name": organization.name}


@router.post("/{org_id}/invitations")
async def invite(org_id: str, body: InviteBody, user: CurrentUser, c: AppContainer) -> dict:
    result = await c.orgs.invite(org_id, user.id, user.name, body.emails, body.role)
    return invite_view(result)


@router.delete("/{org_id}/invitations/{invitation_id}", status_code=204)
async def revoke(org_id: str, invitation_id: str, user: CurrentUser, c: AppContainer) -> Response:
    await c.orgs.revoke_invitation(org_id, user.id, invitation_id)
    return Response(status_code=204)


@router.put("/{org_id}/members/{user_id}")
async def set_role(org_id: str, user_id: str, body: RoleBody, user: CurrentUser, c: AppContainer) -> dict:
    await c.orgs.set_role(org_id, user.id, user_id, body.role)
    return {"ok": True}


@router.delete("/{org_id}/members/{user_id}", status_code=204)
async def remove_member(org_id: str, user_id: str, user: CurrentUser, c: AppContainer) -> Response:
    await c.orgs.remove_member(org_id, user.id, user_id)
    return Response(status_code=204)


def _member_view(member: OrgMember) -> dict:
    return {"user_id": member.user_id, "name": member.name, "email": member.email, "role": member.role}


def _pending_view(invitation: Invitation) -> dict:
    return {"id": invitation.id, "email": invitation.email, "role": invitation.role, "created_at": invitation.created_at}
