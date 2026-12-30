from __future__ import annotations

import hashlib
import hmac
import secrets

from meetmind.common.errors import Invalid, NotFound
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.auth.repositories.auth import UserRepository
from meetmind.modules.guest.models.guest import GUEST_DOMAIN, GuestRequest, GuestStatus
from meetmind.modules.guest.repositories.guest import GuestRepository
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.meeting.models.meeting import Meeting, Role
from meetmind.modules.meeting.models.platform import LIVEKIT
from meetmind.modules.meeting.repositories.meeting import MeetingRepository


# the link is on a public address: whoever holds it can only fill a short queue
_MAX_WAITING = 20
_MAX_ADMITTED = 30
_MAX_REQUESTS = 200
_MAX_NAME = 60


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

    async def overview(self, meeting_id: str, user_id: str) -> tuple[str | None, list[GuestRequest]]:
        await self._access.require_manager(meeting_id, user_id)
        waiting = await self._requests_with(meeting_id, GuestStatus.PENDING)
        link = await self._guests.link(meeting_id)
        return link, waiting

    async def open_link(self, meeting_id: str, user_id: str) -> str:
        await self._access.require_manager(meeting_id, user_id)
        meeting = await self._access.get_open_meeting(meeting_id)
        if meeting.platform != LIVEKIT:
            raise Invalid("Chỉ phòng LiveKit mới mời được khách")

        code = await self._guests.link(meeting_id)
        if code is None:
            code = secrets.token_urlsafe(16)
            await self._guests.set_link(meeting_id, code)
        return code

    async def close_link(self, meeting_id: str, user_id: str) -> None:
        await self._access.require_manager(meeting_id, user_id)
        await self._guests.remove_link(meeting_id)
        await self._changed(meeting_id)

    async def decide(self, meeting_id: str, user_id: str, request_id: str, approve: bool) -> None:
        await self._access.require_manager(meeting_id, user_id)
        request = await self._find_pending(meeting_id, request_id)

        if approve:
            await self._admit(meeting_id, request)
        else:
            await self._guests.decide(request.id, GuestStatus.REJECTED.value, None)
        await self._changed(meeting_id)

    async def meeting_behind(self, code: str) -> Meeting:
        meeting_id = await self._guests.meeting_of(code)
        if meeting_id is None:
            raise NotFound("Mã không còn dùng được. Hãy xin chủ trì mã mới")
        return await self._access.get_open_meeting(meeting_id)

    async def knock(self, code: str, name: str) -> tuple[str, str]:
        meeting = await self.meeting_behind(code)
        name = " ".join(name.split())
        if not name or len(name) > _MAX_NAME:
            raise Invalid(f"Hãy nhập tên, tối đa {_MAX_NAME} ký tự")
        await self._check_queue_not_full(meeting.id)

        secret = secrets.token_urlsafe(24)
        secret_hash = _hash(secret)
        request = await self._guests.add_request(meeting.id, name, secret_hash)
        await self._changed(meeting.id)
        return request.id, secret

    async def answer(self, request_id: str, secret: str) -> GuestRequest:
        request = await self._guests.get_request(request_id)
        if request is None:
            raise NotFound("Không tìm thấy yêu cầu")
        given_hash = _hash(secret)
        is_right_secret = hmac.compare_digest(request.secret_hash, given_hash)
        if not is_right_secret:
            raise NotFound("Không tìm thấy yêu cầu")
        if request.status == GuestStatus.APPROVED:
            await self._access.get_open_meeting(request.meeting_id)
        return request

    async def _requests_with(self, meeting_id: str, status: GuestStatus) -> list[GuestRequest]:
        requests = await self._guests.requests(meeting_id)
        return [request for request in requests if request.status == status]

    async def _changed(self, meeting_id: str) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, {"type": "guests.changed"})

    async def _find_pending(self, meeting_id: str, request_id: str) -> GuestRequest:
        request = await self._guests.get_request(request_id)
        if request is None:
            raise NotFound("Yêu cầu này không còn nữa")

        is_other_meeting = request.meeting_id != meeting_id
        is_already_decided = request.status != GuestStatus.PENDING
        if is_other_meeting or is_already_decided:
            raise NotFound("Yêu cầu này không còn nữa")
        return request

    async def _admit(self, meeting_id: str, request: GuestRequest) -> None:
        await self._access.get_open_meeting(meeting_id)
        admitted = await self._requests_with(meeting_id, GuestStatus.APPROVED)
        if len(admitted) >= _MAX_ADMITTED:
            raise Invalid(f"Mỗi phiên tối đa {_MAX_ADMITTED} khách")

        guest_email = f"guest-{secrets.token_hex(12)}{GUEST_DOMAIN}"
        guest = await self._user_repository.create_user(guest_email, request.name)
        await self._meeting_repository.add_participant(meeting_id, guest.id, Role.MEMBER.value, None)
        await self._guests.decide(request.id, GuestStatus.APPROVED.value, guest.id)
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, {"type": "participants.changed"})

    async def _check_queue_not_full(self, meeting_id: str) -> None:
        requests = await self._guests.requests(meeting_id)
        waiting = [request for request in requests if request.status == GuestStatus.PENDING]
        if len(waiting) >= _MAX_WAITING or len(requests) >= _MAX_REQUESTS:
            raise Invalid("Đang có quá nhiều người chờ. Thử lại sau ít phút")


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()
