"""Organizations, their members and invitations."""
from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, new_id as _id, save, to_model as _to, update_where, utc_now as _now
from meetmind.modules.auth.auth_model import User
from meetmind.modules.auth.user_repository import UserRow
from meetmind.modules.organization.organization_model import Invitation, OrgMember, Organization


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


class SqlOrganizationRepository:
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
        return _to(Organization, row)

    async def get_org(self, org_id: str) -> Organization | None:
        async with self._session() as s:
            row = await s.get(OrgRow, org_id)
        return _to(Organization, row) if row else None

    async def update_org(self, org_id: str, **fields_: Any) -> None:
        await update_where(self._session, OrgRow, [OrgRow.id == org_id], fields_)

    async def list_orgs_for_user(self, user_id: str) -> list[tuple[Organization, str]]:
        stmt = (
            select(OrgRow, OrgMemberRow.role)
            .join(OrgMemberRow, OrgMemberRow.org_id == OrgRow.id)
            .where(OrgMemberRow.user_id == user_id)
            .order_by(OrgRow.created_at)
        )
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        return [(_to(Organization, o), role) for o, role in rows]

    async def add_org_member(self, org_id: str, user_id: str, role: str) -> None:
        await save(self._session, OrgMemberRow(org_id=org_id, user_id=user_id, role=role))

    async def get_org_member(self, org_id: str, user_id: str) -> OrgMember | None:
        stmt = (
            select(OrgMemberRow, UserRow)
            .join(UserRow, UserRow.id == OrgMemberRow.user_id)
            .where(OrgMemberRow.org_id == org_id, OrgMemberRow.user_id == user_id)
        )
        async with self._session() as s:
            result = (await s.execute(stmt)).first()
        return _to(OrgMember, result[0], name=result[1].name, email=result[1].email) if result else None

    async def list_org_members(self, org_id: str) -> list[OrgMember]:
        stmt = select(OrgMemberRow, UserRow).join(UserRow, UserRow.id == OrgMemberRow.user_id).where(OrgMemberRow.org_id == org_id)
        async with self._session() as s:
            rows = (await s.execute(stmt)).all()
        return [_to(OrgMember, mem, name=u.name, email=u.email) for mem, u in rows]

    async def update_org_member(self, org_id: str, user_id: str, role: str) -> None:
        await update_where(self._session, OrgMemberRow, [OrgMemberRow.org_id == org_id, OrgMemberRow.user_id == user_id], {"role": role})

    async def remove_org_member(self, org_id: str, user_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(OrgMemberRow).where(OrgMemberRow.org_id == org_id, OrgMemberRow.user_id == user_id))
            await s.commit()

    # invitations (only the ones still waiting are listed or found)
    async def add_invitation(self, inv: Invitation) -> Invitation:
        values = {f.name: getattr(inv, f.name) for f in fields(Invitation) if f.name not in ("created_at", "accepted_at")}
        row = await save(self._session, InvitationRow(**values))
        return _to(Invitation, row)

    async def get_invitation(self, inv_id: str) -> Invitation | None:
        async with self._session() as s:
            row = await s.get(InvitationRow, inv_id)
        return _to(Invitation, row) if row else None

    async def list_invitations(self, org_id: str) -> list[Invitation]:
        stmt = select(InvitationRow).where(InvitationRow.org_id == org_id, InvitationRow.accepted_at.is_(None)).order_by(InvitationRow.created_at)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [_to(Invitation, r) for r in rows]

    async def find_invitations(self, email: str) -> list[Invitation]:
        stmt = select(InvitationRow).where(InvitationRow.email == email.lower(), InvitationRow.accepted_at.is_(None))
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [_to(Invitation, r) for r in rows]

    async def mark_invitation_accepted(self, inv_id: str) -> None:
        await update_where(self._session, InvitationRow, [InvitationRow.id == inv_id], {"accepted_at": _now()})

    async def delete_invitation(self, inv_id: str) -> None:
        async with self._session() as s:
            await s.execute(delete(InvitationRow).where(InvitationRow.id == inv_id))
            await s.commit()

    async def get_user(self, user_id: str) -> User | None:
        async with self._session() as s:
            row = await s.get(UserRow, user_id)
        return _to(User, row) if row else None

    async def get_user_by_email(self, email: str) -> User | None:
        async with self._session() as s:
            row = (await s.execute(select(UserRow).where(UserRow.email == email.lower()))).scalar_one_or_none()
        return _to(User, row) if row else None
