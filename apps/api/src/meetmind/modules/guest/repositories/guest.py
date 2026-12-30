from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id
from meetmind.modules.guest.models.guest import GuestLink, GuestRequest, GuestStatus


class GuestRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def link(self, meeting_id: str) -> str | None:
        async with self._session() as s:
            row = await s.get(GuestLink, meeting_id)
        return row.code if row else None

    async def meeting_of(self, code: str) -> str | None:
        stmt = select(GuestLink.meeting_id).where(GuestLink.code == code)
        async with self._session() as s:
            return (await s.execute(stmt)).scalar_one_or_none()

    async def set_link(self, meeting_id: str, code: str) -> None:
        async with self._session() as s:
            await s.merge(GuestLink(meeting_id=meeting_id, code=code))
            await s.commit()

    async def remove_link(self, meeting_id: str) -> None:
        waiting = GuestRequest.status == GuestStatus.PENDING.value
        async with self._session() as s:
            await s.execute(delete(GuestLink).where(GuestLink.meeting_id == meeting_id))
            await s.execute(
                update(GuestRequest)
                .where(GuestRequest.meeting_id == meeting_id, waiting)
                .values(status=GuestStatus.REJECTED.value)
            )
            await s.commit()

    async def add_request(self, meeting_id: str, name: str, secret_hash: str) -> GuestRequest:
        row = GuestRequest(id=new_id(), meeting_id=meeting_id, name=name, secret_hash=secret_hash, status=GuestStatus.PENDING.value)
        async with self._session() as s:
            s.add(row)
            await s.commit()
        return row

    async def get_request(self, request_id: str) -> GuestRequest | None:
        async with self._session() as s:
            row = await s.get(GuestRequest, request_id)
        return row if row else None

    async def requests(self, meeting_id: str) -> list[GuestRequest]:
        stmt = select(GuestRequest).where(GuestRequest.meeting_id == meeting_id).order_by(GuestRequest.created_at)
        async with self._session() as s:
            rows = (await s.execute(stmt)).scalars().all()
        return [row for row in rows]

    async def decide(self, request_id: str, status: str, user_id: str | None) -> None:
        async with self._session() as s:
            await s.execute(update(GuestRequest).where(GuestRequest.id == request_id).values(status=status, user_id=user_id))
            await s.commit()
