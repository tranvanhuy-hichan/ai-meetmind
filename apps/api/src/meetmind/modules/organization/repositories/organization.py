from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id, utc_now
from meetmind.modules.auth.models.auth import User
from meetmind.modules.organization.models.organization import Invitation, OrgMember, Organization


class OrganizationRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def create_org(self, name: str, owner_id: str) -> Organization:
        organization = Organization(id=new_id(), name=name)
        async with self._session() as session:
            session.add(organization)
            await session.flush()
            owner = OrgMember(org_id=organization.id, user_id=owner_id, role="owner")
            session.add(owner)
            await session.commit()
        return organization

    async def get_org(self, org_id: str) -> Organization | None:
        async with self._session() as session:
            organization = await session.get(Organization, org_id)
        return organization

    async def update_org_name(self, org_id: str, name: str) -> None:
        statement = update(Organization).where(Organization.id == org_id).values(name=name)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def list_orgs_for_user(self, user_id: str) -> list[tuple[Organization, str]]:
        statement = (
            select(Organization, OrgMember.role)
            .join(OrgMember, OrgMember.org_id == Organization.id)
            .where(OrgMember.user_id == user_id)
            .order_by(Organization.created_at)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            rows = result.all()
        return [(organization, role) for organization, role in rows]

    async def add_org_member(self, org_id: str, user_id: str, role: str) -> None:
        member = OrgMember(org_id=org_id, user_id=user_id, role=role)
        async with self._session() as session:
            session.add(member)
            await session.commit()

    async def get_org_member(self, org_id: str, user_id: str) -> OrgMember | None:
        statement = (
            select(OrgMember, User)
            .join(User, User.id == OrgMember.user_id)
            .where(OrgMember.org_id == org_id, OrgMember.user_id == user_id)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            row = result.first()
        if row is None:
            return None
        member, user = row
        return _with_name(member, user)

    async def list_org_members(self, org_id: str) -> list[OrgMember]:
        statement = select(OrgMember, User).join(User, User.id == OrgMember.user_id).where(OrgMember.org_id == org_id)
        async with self._session() as session:
            result = await session.execute(statement)
            rows = result.all()
        return [_with_name(member, user) for member, user in rows]

    async def update_org_member(self, org_id: str, user_id: str, role: str) -> None:
        statement = (
            update(OrgMember)
            .where(OrgMember.org_id == org_id, OrgMember.user_id == user_id)
            .values(role=role)
        )
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def remove_org_member(self, org_id: str, user_id: str) -> None:
        statement = delete(OrgMember).where(OrgMember.org_id == org_id, OrgMember.user_id == user_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    # invitations (only the ones still waiting are listed or found)
    async def add_invitation(self, inv: Invitation) -> Invitation:
        async with self._session() as session:
            session.add(inv)
            await session.commit()
        return inv

    async def get_invitation(self, inv_id: str) -> Invitation | None:
        async with self._session() as session:
            invitation = await session.get(Invitation, inv_id)
        return invitation

    async def list_invitations(self, org_id: str) -> list[Invitation]:
        statement = (
            select(Invitation)
            .where(Invitation.org_id == org_id, Invitation.accepted_at.is_(None))
            .order_by(Invitation.created_at)
        )
        async with self._session() as session:
            result = await session.execute(statement)
            invitations = result.scalars().all()
        return list(invitations)

    async def find_invitations(self, email: str) -> list[Invitation]:
        statement = select(Invitation).where(Invitation.email == email.lower(), Invitation.accepted_at.is_(None))
        async with self._session() as session:
            result = await session.execute(statement)
            invitations = result.scalars().all()
        return list(invitations)

    async def mark_invitation_accepted(self, inv_id: str) -> None:
        statement = update(Invitation).where(Invitation.id == inv_id).values(accepted_at=utc_now())
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete_invitation(self, inv_id: str) -> None:
        statement = delete(Invitation).where(Invitation.id == inv_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def get_user(self, user_id: str) -> User | None:
        async with self._session() as session:
            user = await session.get(User, user_id)
        return user

    async def get_user_by_email(self, email: str) -> User | None:
        statement = select(User).where(User.email == email.lower())
        async with self._session() as session:
            result = await session.execute(statement)
            user = result.scalar_one_or_none()
        return user


def _with_name(member: OrgMember, user: User) -> OrgMember:
    member.name = user.name
    member.email = user.email
    return member
