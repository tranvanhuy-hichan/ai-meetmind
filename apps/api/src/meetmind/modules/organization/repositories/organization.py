from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.modules.auth.repositories.auth import user_from_row
from meetmind.common.database import Base, new_id as _id, utc_now as _now
from meetmind.modules.auth.models.auth import User
from meetmind.modules.auth.repositories.auth import UserRow
from meetmind.modules.organization.models.organization import Invitation, OrgMember, Organization


class OrgRow(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class OrgMemberRow(Base):
    __tablename__ = "org_members"
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))


class InvitationRow(Base):
    __tablename__ = "invitations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    meeting_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    invited_by: Mapped[str] = mapped_column(String(32))
    role: Mapped[str] = mapped_column(String(16), default="member")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def organization_from_row(row: OrgRow) -> Organization:
    return Organization(
        id=row.id,
        name=row.name,
        created_at=row.created_at,
    )


def invitation_from_row(row: InvitationRow) -> Invitation:
    return Invitation(
        id=row.id,
        email=row.email,
        org_id=row.org_id,
        invited_by=row.invited_by,
        role=row.role,
        meeting_id=row.meeting_id,
        created_at=row.created_at,
        accepted_at=row.accepted_at,
    )


def org_member_from_row(row: OrgMemberRow, name: str, email: str) -> OrgMember:
    return OrgMember(
        org_id=row.org_id,
        user_id=row.user_id,
        role=row.role,
        name=name,
        email=email,
    )


class OrganizationRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    # organizations
    async def create_org(self, name: str, owner_id: str) -> Organization:
        row = OrgRow(name=name)
        async with self._session() as s:
            s.add(row)
            await s.flush()
            s.add(OrgMemberRow(org_id=row.id, user_id=owner_id, role="owner"))
            await s.commit()
        return organization_from_row(row)

    async def get_org(self, org_id: str) -> Organization | None:
        async with self._session() as s:
            row = await s.get(OrgRow, org_id)
        return organization_from_row(row) if row else None

    async def update_org_name(self, org_id: str, name: str) -> None:
        statement = update(OrgRow).where(OrgRow.id == org_id).values(name=name)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def list_orgs_for_user(self, user_id: str) -> list[tuple[Organization, str]]:
        stmt = (
            select(OrgRow, OrgMemberRow.role)
            .join(OrgMemberRow, OrgMemberRow.org_id == OrgRow.id)
            .where(OrgMemberRow.user_id == user_id)
            .order_by(OrgRow.created_at)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        return [(organization_from_row(o), role) for o, role in rows]

    async def add_org_member(self, org_id: str, user_id: str, role: str) -> None:
        row = OrgMemberRow(org_id=org_id, user_id=user_id, role=role)
        async with self._session() as session:
            session.add(row)
            await session.commit()

    async def get_org_member(self, org_id: str, user_id: str) -> OrgMember | None:
        stmt = (
            select(OrgMemberRow, UserRow)
            .join(UserRow, UserRow.id == OrgMemberRow.user_id)
            .where(OrgMemberRow.org_id == org_id, OrgMemberRow.user_id == user_id)
        )
        async with self._session() as s:
            result = (await s.execute(stmt)).first()
        return org_member_from_row(result[0], result[1].name, result[1].email) if result else None

    async def list_org_members(self, org_id: str) -> list[OrgMember]:
        stmt = select(OrgMemberRow, UserRow).join(UserRow, UserRow.id == OrgMemberRow.user_id).where(OrgMemberRow.org_id == org_id)
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        return [org_member_from_row(mem, u.name, u.email) for mem, u in rows]

    async def update_org_member(self, org_id: str, user_id: str, role: str) -> None:
        statement = update(OrgMemberRow).where(
            OrgMemberRow.org_id == org_id,
            OrgMemberRow.user_id == user_id,
        ).values(role=role)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def remove_org_member(self, org_id: str, user_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(OrgMemberRow).where(OrgMemberRow.org_id == org_id, OrgMemberRow.user_id == user_id))
            await s.commit()

    # invitations (only the ones still waiting are listed or found)
    async def add_invitation(self, inv: Invitation) -> Invitation:
        row = InvitationRow(
            id=inv.id,
            email=inv.email,
            org_id=inv.org_id,
            invited_by=inv.invited_by,
            role=inv.role,
            meeting_id=inv.meeting_id,
        )
        async with self._session() as session:
            session.add(row)
            await session.commit()
        return invitation_from_row(row)

    async def get_invitation(self, inv_id: str) -> Invitation | None:
        async with self._session() as s:
            row = await s.get(InvitationRow, inv_id)
        return invitation_from_row(row) if row else None

    async def list_invitations(self, org_id: str) -> list[Invitation]:
        stmt = select(InvitationRow).where(InvitationRow.org_id == org_id, InvitationRow.accepted_at.is_(None)).order_by(InvitationRow.created_at)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [invitation_from_row(r) for r in rows]

    async def find_invitations(self, email: str) -> list[Invitation]:
        stmt = select(InvitationRow).where(InvitationRow.email == email.lower(), InvitationRow.accepted_at.is_(None))
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [invitation_from_row(r) for r in rows]

    async def mark_invitation_accepted(self, inv_id: str) -> None:
        statement = update(InvitationRow).where(InvitationRow.id == inv_id).values(accepted_at=_now())
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()

    async def delete_invitation(self, inv_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(InvitationRow).where(InvitationRow.id == inv_id))
            await s.commit()

    async def get_user(self, user_id: str) -> User | None:
        async with self._session() as s:
            row = await s.get(UserRow, user_id)
        return user_from_row(row) if row else None

    async def get_user_by_email(self, email: str) -> User | None:
        async with self._session() as s:
            row = (await s.execute(select(UserRow).where(UserRow.email == email.lower()))).scalar_one_or_none()
        return user_from_row(row) if row else None
