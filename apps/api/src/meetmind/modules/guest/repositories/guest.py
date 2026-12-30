from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from meetmind.common.database import new_id
from meetmind.modules.guest.models.guest import GuestLink, GuestRequest, GuestStatus


class GuestRepository:
    def __init__(self, session: async_sessionmaker[AsyncSession]):
        self._session = session

    async def link(self, meeting_id: str) -> str | None:
        async with self._session() as session:
            guest_link = await session.get(GuestLink, meeting_id)
        if guest_link is None:
            return None
        return guest_link.code

    async def meeting_of(self, code: str) -> str | None:
        statement = select(GuestLink.meeting_id).where(GuestLink.code == code)
        async with self._session() as session:
            result = await session.execute(statement)
            meeting_id = result.scalar_one_or_none()
        return meeting_id

    async def set_link(self, meeting_id: str, code: str) -> None:
        guest_link = GuestLink(meeting_id=meeting_id, code=code)
        async with self._session() as session:
            await session.merge(guest_link)
            await session.commit()

    async def remove_link(self, meeting_id: str) -> None:
        delete_link = delete(GuestLink).where(GuestLink.meeting_id == meeting_id)
        reject_waiting = (
            update(GuestRequest)
            .where(GuestRequest.meeting_id == meeting_id, GuestRequest.status == GuestStatus.PENDING.value)
            .values(status=GuestStatus.REJECTED.value)
        )
        async with self._session() as session:
            await session.execute(delete_link)
            await session.execute(reject_waiting)
            await session.commit()

    async def add_request(self, meeting_id: str, name: str, secret_hash: str) -> GuestRequest:
        request = GuestRequest(
            id=new_id(),
            meeting_id=meeting_id,
            name=name,
            secret_hash=secret_hash,
            status=GuestStatus.PENDING.value,
        )
        async with self._session() as session:
            session.add(request)
            await session.commit()
        return request

    async def get_request(self, request_id: str) -> GuestRequest | None:
        async with self._session() as session:
            request = await session.get(GuestRequest, request_id)
        return request

    async def requests(self, meeting_id: str) -> list[GuestRequest]:
        statement = select(GuestRequest).where(GuestRequest.meeting_id == meeting_id).order_by(GuestRequest.created_at)
        async with self._session() as session:
            result = await session.execute(statement)
            requests = result.scalars().all()
        return list(requests)

    async def decide(self, request_id: str, status: str, user_id: str | None) -> None:
        statement = update(GuestRequest).where(GuestRequest.id == request_id).values(status=status, user_id=user_id)
        async with self._session() as session:
            await session.execute(statement)
            await session.commit()
