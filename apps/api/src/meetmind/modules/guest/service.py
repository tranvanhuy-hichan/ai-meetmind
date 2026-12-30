"""Letting people without an account into one meeting: a link from the host, a name, and the host's yes."""
from __future__ import annotations

import hashlib
import hmac
import secrets

from meetmind.common.checks import require_found
from meetmind.common.errors import Invalid, NotFound
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.auth.repository import UserRepository
from meetmind.modules.guest.model import GUEST_DOMAIN, GuestRequest, GuestStatus
from meetmind.modules.guest.repository import GuestRepository
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.meeting.models.meeting import Meeting, Role
from meetmind.modules.meeting.models.platform import LIVEKIT
from meetmind.modules.meeting.repositories.meeting import MeetingRepository


# the link is on a public address: whoever holds it can only fill a short queue
_MAX_WAITING = 20
_MAX_ADMITTED = 30
_MAX_REQUESTS = 200
_MAX_NAME = 60


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class GuestService:
    def __init__(
        self,
        user_repository: UserRepository,
        meeting_repository: MeetingRepository,
        access: AccessService,
        guests: GuestRepository,
        bus: EventBus,
    ):
        self._user_repository = user_repository
        self._meeting_repository = meeting_repository
        self._access = access
        self._guests = guests
        self._bus = bus

    # --- the host ----------------------------------------------------------------------------------------------

    async def overview(self, meeting_id: str, user_id: str) -> tuple[str | None, list[GuestRequest]]:
        """The code of the link, if there is one, and who is waiting."""
        await self._access.manager(meeting_id, user_id)
        waiting = [r for r in await self._guests.requests(meeting_id) if r.status == GuestStatus.PENDING]
        return await self._guests.link(meeting_id), waiting

    async def open_link(self, meeting_id: str, user_id: str) -> str:
        await self._access.manager(meeting_id, user_id)
        meeting = await self._access.open_meeting(meeting_id)
        if meeting.platform != LIVEKIT:
            raise Invalid("Chỉ phòng LiveKit mới mời được khách")
        code = await self._guests.link(meeting_id)
        if code is None:
            code = secrets.token_urlsafe(16)
            await self._guests.set_link(meeting_id, code)
        return code

    async def close_link(self, meeting_id: str, user_id: str) -> None:
        await self._access.manager(meeting_id, user_id)
        await self._guests.remove_link(meeting_id)
        await self._changed(meeting_id)

    async def decide(self, meeting_id: str, user_id: str, request_id: str, approve: bool) -> None:
        await self._access.manager(meeting_id, user_id)
        request = await self._guests.get_request(request_id)
        if request is None or request.meeting_id != meeting_id or request.status != GuestStatus.PENDING:
            raise NotFound("Yêu cầu này không còn nữa")
        if not approve:
            await self._guests.decide(request.id, GuestStatus.REJECTED.value, None)
            await self._changed(meeting_id)
            return
        await self._access.open_meeting(meeting_id)
        admitted = [r for r in await self._guests.requests(meeting_id) if r.status == GuestStatus.APPROVED]
        if len(admitted) >= _MAX_ADMITTED:
            raise Invalid(f"Mỗi phiên tối đa {_MAX_ADMITTED} khách")
        guest = await self._user_repository.create_user(f"guest-{secrets.token_hex(12)}{GUEST_DOMAIN}", request.name)
        await self._meeting_repository.add_participant(meeting_id, guest.id, Role.MEMBER.value, None)
        await self._guests.decide(request.id, GuestStatus.APPROVED.value, guest.id)
        await self._bus.publish(meeting_topic(meeting_id), {"type": "participants.changed"})
        await self._changed(meeting_id)

    # --- the guest ---------------------------------------------------------------------------------------------

    async def meeting_behind(self, code: str) -> Meeting:
        meeting_id = require_found(await self._guests.meeting_of(code), "Mã không còn dùng được. Hãy xin chủ trì mã mới")
        return await self._access.open_meeting(meeting_id)

    async def knock(self, code: str, name: str) -> tuple[str, str]:
        """Returns the id of the request and the secret that only this browser holds."""
        meeting = await self.meeting_behind(code)
        name = " ".join(name.split())
        if not name or len(name) > _MAX_NAME:
            raise Invalid(f"Hãy nhập tên, tối đa {_MAX_NAME} ký tự")
        requests = await self._guests.requests(meeting.id)
        waiting = [r for r in requests if r.status == GuestStatus.PENDING]
        if len(waiting) >= _MAX_WAITING or len(requests) >= _MAX_REQUESTS:
            raise Invalid("Đang có quá nhiều người chờ. Thử lại sau ít phút")
        secret = secrets.token_urlsafe(24)
        request = await self._guests.add_request(meeting.id, name, _hash(secret))
        await self._changed(meeting.id)
        return request.id, secret

    async def answer(self, request_id: str, secret: str) -> GuestRequest:
        request = await self._guests.get_request(request_id)
        if request is None or not hmac.compare_digest(request.secret_hash, _hash(secret)):
            raise NotFound("Không tìm thấy yêu cầu")
        if request.status == GuestStatus.APPROVED:
            await self._access.open_meeting(request.meeting_id)
        return request

    async def _changed(self, meeting_id: str) -> None:
        await self._bus.publish(meeting_topic(meeting_id), {"type": "guests.changed"})
