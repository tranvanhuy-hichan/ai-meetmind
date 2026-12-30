from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id, utc_now as _now
from meetmind.modules.auth.models.auth import User
from meetmind.modules.organization.models.organization import Invitation, OrgMember, Organization


def _with_name(row: OrgMember, user: User) -> OrgMember:
    row.name = user.name
    row.email = user.email
    return row


class OrganizationRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # organizations
    async def create_org(self, name: str, owner_id: str) -> Organization:
        row = Organization(id=new_id(), name=name)
        async with self._session() as s:
            s.add(row)
            await s.flush()
            s.add(OrgMember(org_id=row.id, user_id=owner_id, role="owner"))
            await s.commit()
        return row

    async def get_org(self, org_id: str) -> Organization | None:
        async with self._session() as s:
            row = await s.get(Organization, org_id)
        return row if row else None

    async def update_org_name(self, org_id: str, name: str) -> None:
        statement = update(Organization).where(Organization.id == org_id).values(name=name)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def list_orgs_for_user(self, user_id: str) -> list[tuple[Organization, str]]:
        stmt = (
            select(Organization, OrgMember.role)
            .join(OrgMember, OrgMember.org_id == Organization.id)
            .where(OrgMember.user_id == user_id)
            .order_by(Organization.created_at)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        return [(o, role) for o, role in rows]

    async def add_org_member(self, org_id: str, user_id: str, role: str) -> None:
        row = OrgMember(org_id=org_id, user_id=user_id, role=role)
        async with self._session() as session:
            session.add(row)
            await session.commit()

    async def get_org_member(self, org_id: str, user_id: str) -> OrgMember | None:
        stmt = (
            select(OrgMember, User)
            .join(User, User.id == OrgMember.user_id)
            .where(OrgMember.org_id == org_id, OrgMember.user_id == user_id)
        )
        async with self._session() as s:
            result = (await s.execute(stmt)).first()
        return _with_name(result[0], result[1]) if result else None

    async def list_org_members(self, org_id: str) -> list[OrgMember]:
        stmt = select(OrgMember, User).join(User, User.id == OrgMember.user_id).where(OrgMember.org_id == org_id)
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        return [_with_name(mem, u) for mem, u in rows]

    async def update_org_member(self, org_id: str, user_id: str, role: str) -> None:
        statement = update(OrgMember).where(
            OrgMember.org_id == org_id,
            OrgMember.user_id == user_id,
        ).values(role=role)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def remove_org_member(self, org_id: str, user_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(OrgMember).where(OrgMember.org_id == org_id, OrgMember.user_id == user_id))
            await s.commit()

    # invitations (only the ones still waiting are listed or found)
    async def add_invitation(self, inv: Invitation) -> Invitation:
        async with self._session() as session:
            session.add(inv)
            await session.commit()
        return inv

    async def get_invitation(self, inv_id: str) -> Invitation | None:
        async with self._session() as s:
            row = await s.get(Invitation, inv_id)
        return row if row else None

    async def list_invitations(self, org_id: str) -> list[Invitation]:
        stmt = select(Invitation).where(Invitation.org_id == org_id, Invitation.accepted_at.is_(None)).order_by(Invitation.created_at)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [r for r in rows]

    async def find_invitations(self, email: str) -> list[Invitation]:
        stmt = select(Invitation).where(Invitation.email == email.lower(), Invitation.accepted_at.is_(None))
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [r for r in rows]

    async def mark_invitation_accepted(self, inv_id: str) -> None:
        statement = update(Invitation).where(Invitation.id == inv_id).values(accepted_at=_now())
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete_invitation(self, inv_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(Invitation).where(Invitation.id == inv_id))
            await s.commit()

    async def get_user(self, user_id: str) -> User | None:
        async with self._session() as s:
            row = await s.get(User, user_id)
        return row if row else None

    async def get_user_by_email(self, email: str) -> User | None:
        async with self._session() as s:
            row = (await s.execute(select(User).where(User.email == email.lower()))).scalar_one_or_none()
        return row if row else None
