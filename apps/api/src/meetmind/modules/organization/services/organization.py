from __future__ import annotations

from urllib.parse import quote

from meetmind.common.errors import Invalid, NotFound, PermissionDenied
from meetmind.common.mail import org_invite_mail
from meetmind.modules.auth.services.auth import normalize_email
from meetmind.modules.organization.services.invitation import InvitationService
from meetmind.modules.organization.models.organization import Invitation, InviteResult, OrgMember, OrgRole, Organization
from meetmind.modules.organization.repositories.organization import OrganizationRepository

MAX_INVITES_AT_ONCE = 50
MAX_NAME_LENGTH = 120
ROLE_ORDER = {"owner": 0, "admin": 1, "member": 2}


class OrgService:
    def __init__(self, organization_repository: OrganizationRepository, invitations: InvitationService, app_url: str):
        self._organization_repository = organization_repository
        self._invitations = invitations
        self._app_url = app_url

    async def create(self, user_id: str, name: str) -> Organization:
        checked_name = self._check_name(name)
        return await self._organization_repository.create_org(checked_name, user_id)

    async def list_for_user(self, user_id: str) -> list[tuple[Organization, str]]:
        return await self._organization_repository.list_orgs_for_user(user_id)

    async def get(self, org_id: str, user_id: str) -> tuple[Organization, OrgMember]:
        organization = await self._organization_repository.get_org(org_id)
        member = await self._organization_repository.get_org_member(org_id, user_id)
        if organization is None or member is None:
            raise NotFound("Không tìm thấy tổ chức")    # same answer for outsiders: do not reveal it exists
        return organization, member

    async def rename(self, org_id: str, actor_id: str, name: str) -> Organization:
        organization, _ = await self._require_manager(org_id, actor_id)
        checked_name = self._check_name(name)

        await self._organization_repository.update_org_name(org_id, checked_name)
        organization.name = checked_name
        return organization

    async def member_count(self, org_id: str) -> int:
        members = await self._organization_repository.list_org_members(org_id)
        return len(members)

    async def members(self, org_id: str, user_id: str) -> list[OrgMember]:
        await self.get(org_id, user_id)
        members = await self._organization_repository.list_org_members(org_id)
        return sorted(members, key=_member_sort_key)

    async def pending(self, org_id: str, user_id: str) -> list[Invitation]:
        await self._require_manager(org_id, user_id)
        invitations = await self._organization_repository.list_invitations(org_id)
        return [invitation for invitation in invitations if invitation.meeting_id is None]

    async def invite(self, org_id: str, actor_id: str, actor_name: str, emails: list[str], role: str) -> InviteResult:
        organization, actor = await self._require_manager(org_id, actor_id)
        self._check_invite_role(actor, role)
        cleaned_emails = clean_emails(emails)

        result = InviteResult()
        for email in cleaned_emails:
            user = await self._organization_repository.get_user_by_email(email)
            has_account = user is not None

            if has_account:
                is_new = await self._add_if_not_member(org_id, user.id, role)
            else:
                is_new = await self._invitations.remember(email, org_id, actor_id, role, None)

            if not is_new:
                result.skipped.append(email)
                continue
            if has_account:
                result.added.append(email)
            else:
                result.invited.append(email)

            link = login_link(self._app_url, email)
            mail = org_invite_mail(email, organization.name, actor_name, link, has_account)
            await self._invitations.notify(mail, result)
        return result

    async def revoke_invitation(self, org_id: str, actor_id: str, invitation_id: str) -> None:
        await self._require_manager(org_id, actor_id)

        invitation = await self._organization_repository.get_invitation(invitation_id)
        if invitation is None or invitation.org_id != org_id:
            raise NotFound("Không tìm thấy lời mời")

        await self._organization_repository.delete_invitation(invitation_id)

    async def set_role(self, org_id: str, actor_id: str, target_id: str, role: str) -> None:
        _, actor = await self.get(org_id, actor_id)
        if actor.role != OrgRole.OWNER.value:
            raise PermissionDenied("Chỉ chủ sở hữu mới đổi được vai trò")
        valid_roles = [org_role.value for org_role in OrgRole]
        if role not in valid_roles:
            raise Invalid("Vai trò không hợp lệ")

        target = await self._find_member(org_id, target_id)
        is_losing_ownership = target.role == OrgRole.OWNER.value and role != OrgRole.OWNER.value
        if is_losing_ownership:
            await self._require_other_owner(org_id, target_id)

        await self._organization_repository.update_org_member(org_id, target_id, role)

    async def remove_member(self, org_id: str, actor_id: str, target_id: str) -> None:
        _, actor = await self.get(org_id, actor_id)
        target = await self._find_member(org_id, target_id)

        is_leaving = actor_id == target_id
        if not is_leaving:
            self._check_can_remove(actor, target)
        if target.role == OrgRole.OWNER.value:
            await self._require_other_owner(org_id, target_id)

        await self._organization_repository.remove_org_member(org_id, target_id)

    @staticmethod
    def _check_name(name: str) -> str:
        name = name.strip()
        if not name:
            raise Invalid("Tên tổ chức không được để trống")
        return name[:MAX_NAME_LENGTH]

    async def _require_manager(self, org_id: str, user_id: str) -> tuple[Organization, OrgMember]:
        organization, member = await self.get(org_id, user_id)
        role = OrgRole(member.role)
        if not role.can_manage:
            raise PermissionDenied("Chỉ chủ sở hữu hoặc quản trị viên mới có quyền này")
        return organization, member

    @staticmethod
    def _check_invite_role(actor: OrgMember, role: str) -> None:
        if role not in (OrgRole.ADMIN.value, OrgRole.MEMBER.value):
            raise Invalid("Vai trò không hợp lệ")
        if role == OrgRole.ADMIN.value and actor.role != OrgRole.OWNER.value:
            raise PermissionDenied("Chỉ chủ sở hữu mới mời được quản trị viên")

    async def _add_if_not_member(self, org_id: str, user_id: str, role: str) -> bool:
        member = await self._organization_repository.get_org_member(org_id, user_id)
        if member is not None:
            return False
        await self._organization_repository.add_org_member(org_id, user_id, role)
        return True

    async def _find_member(self, org_id: str, user_id: str) -> OrgMember:
        member = await self._organization_repository.get_org_member(org_id, user_id)
        if member is None:
            raise NotFound("Không tìm thấy thành viên")
        return member

    async def _require_other_owner(self, org_id: str, leaving_id: str) -> None:
        members = await self._organization_repository.list_org_members(org_id)
        for member in members:
            if member.role == OrgRole.OWNER.value and member.user_id != leaving_id:
                return
        raise Invalid("Tổ chức phải còn ít nhất một chủ sở hữu")

    @staticmethod
    def _check_can_remove(actor: OrgMember, target: OrgMember) -> None:
        if not OrgRole(actor.role).can_manage:
            raise PermissionDenied("Bạn không có quyền xóa thành viên")
        if actor.role == OrgRole.ADMIN.value and target.role != OrgRole.MEMBER.value:
            raise PermissionDenied("Quản trị viên chỉ xóa được thành viên thường")


def login_link(app_url: str, email: str, next_path: str = "/") -> str:
    base = app_url.rstrip("/")
    return f"{base}/login?email={quote(email)}&next={quote(next_path)}"


def clean_emails(emails: list[str]) -> list[str]:
    cleaned_emails: list[str] = []
    for email in emails:
        if not email.strip():
            continue
        normalized_email = normalize_email(email)
        if normalized_email not in cleaned_emails:
            cleaned_emails.append(normalized_email)

    if not cleaned_emails:
        raise Invalid("Chưa nhập địa chỉ email nào")
    if len(cleaned_emails) > MAX_INVITES_AT_ONCE:
        raise Invalid(f"Chỉ mời tối đa {MAX_INVITES_AT_ONCE} email mỗi lần")
    return cleaned_emails


def _member_sort_key(member: OrgMember) -> tuple[int, str]:
    rank = ROLE_ORDER.get(member.role, len(ROLE_ORDER))
    return rank, member.name.lower()
