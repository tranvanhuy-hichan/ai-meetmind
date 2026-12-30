from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from meetmind.common.dates import as_utc
from meetmind.common.errors import Invalid, NotFound, PermissionDenied
from meetmind.common.languages import LANGUAGES
from meetmind.common.mail import meeting_invite_mail
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.auth.auth_service import normalize_email
from meetmind.modules.guest.guest_model import is_guest
from meetmind.modules.live.live_pipeline_service import LivePipeline
from meetmind.modules.meeting.access_service import AccessService
from meetmind.modules.meeting.meeting_model import Meeting, MeetingStatus, Participant, Role
from meetmind.modules.meeting.meeting_ports import MeetingRepository
from meetmind.modules.meeting.platform_model import LABEL, LIVEKIT, check_url, detect_platform, livekit_link, validate_platform
from meetmind.modules.organization.invitation_service import InvitationService
from meetmind.modules.organization.organization_model import InviteResult
from meetmind.modules.organization.organization_ports import OrganizationRepository
from meetmind.modules.organization.organization_service import MAX_INVITES_AT_ONCE, login_link

MAX_TITLE_LENGTH = 200  # the column holds 255


def validate_schedule(scheduled_at: datetime | None) -> datetime | None:
    if scheduled_at is None:
        return None
    moment = as_utc(scheduled_at)
    if moment < datetime.now(timezone.utc) - timedelta(minutes=5):
        raise Invalid("Giờ họp đã qua, hãy chọn giờ khác")
    return moment


def validate_lang(lang: str | None) -> str | None:
    if lang in (None, "", "orig"):
        return None
    if lang not in LANGUAGES:
        raise Invalid(f"Ngôn ngữ không được hỗ trợ: {lang}")
    return lang

log = logging.getLogger(__name__)


class MeetingService:
    def __init__(
        self,
        organization_repository: OrganizationRepository, meeting_repository: MeetingRepository,
        access: AccessService,
        pipeline: LivePipeline,
        bus: EventBus,
        invitations: InvitationService,
        app_url: str,
    ):
        self._organization_repository = organization_repository
        self._meeting_repository = meeting_repository
        self._access = access
        self._pipeline = pipeline
        self._bus = bus
        self._invitations = invitations
        self._app_url = app_url

    async def create(
        self,
        owner_id: str,
        org_id: str,
        title: str,
        meet_url: str | None,
        scheduled_at: datetime | None,
        platform: str | None = None,
        invite_only: bool = True,
        audio_only: bool = False,
        push_to_talk: bool = False,
        same_room: bool = False,
    ) -> Meeting:
        title = title.strip()
        if not title:
            raise Invalid("Tên phiên họp không được để trống")
        if len(title) > MAX_TITLE_LENGTH:
            raise Invalid(f"Tên phiên họp dài tối đa {MAX_TITLE_LENGTH} ký tự")
        if await self._organization_repository.get_org_member(org_id, owner_id) is None:
            raise PermissionDenied("Bạn không thuộc tổ chức này")
        platform = validate_platform(platform or detect_platform(meet_url))
        meeting = await self._meeting_repository.create_meeting(
            org_id, owner_id, title, check_url(meet_url, platform), validate_schedule(scheduled_at), platform, invite_only,
            # the room modes mean nothing to Meet and Zoom, whose clients we do not control
            audio_only=audio_only and platform == LIVEKIT, push_to_talk=push_to_talk and platform == LIVEKIT,
            same_room=same_room and platform == LIVEKIT,
        )
        await self._meeting_repository.add_participant(meeting.id, owner_id, Role.HOST.value, None)
        return meeting

    async def invite_by_email(self, meeting_id: str, actor_id: str, emails: list[str]) -> InviteResult:
        """Add people by email: now if they already have an account, otherwise at their first sign-in."""
        actor = await self._access.manager(meeting_id, actor_id)
        meeting = await self._access.open_meeting(meeting_id)
        cleaned = list(dict.fromkeys(normalize_email(e) for e in emails if e.strip()))
        if not cleaned:
            raise Invalid("Chưa nhập địa chỉ email nào")
        if len(cleaned) > MAX_INVITES_AT_ONCE:
            raise Invalid(f"Chỉ mời tối đa {MAX_INVITES_AT_ONCE} email mỗi lần")
        result = InviteResult()
        for email in cleaned:
            user = await self._organization_repository.get_user_by_email(email)
            if user and await self._meeting_repository.get_participant(meeting_id, user.id):
                result.skipped.append(email)
                continue
            if user:
                await self._meeting_repository.add_participant(meeting_id, user.id, Role.MEMBER.value, None)
                result.added.append(email)
            elif await self._invitations.remember(email, meeting.org_id, actor_id, Role.MEMBER.value, meeting_id):
                result.invited.append(email)
            else:
                result.skipped.append(email)
                continue
            link = login_link(self._app_url, email, f"/meetings/{meeting_id}")
            await self._invitations.notify(meeting_invite_mail(email, meeting.title, actor.name, link, meeting.scheduled_at), result)
        if result.added:
            await self._publish_participants(meeting_id)
        return result

    async def join_by_code(self, user_id: str, code: str) -> Meeting:
        meeting = await self._meeting_repository.get_meeting_by_code(code.strip())
        if meeting is None:
            raise NotFound("Mã tham gia không đúng")
        await self._add_member(meeting.id, user_id)
        return meeting

    async def join_from_org(self, user_id: str, meeting_id: str) -> Meeting:
        """A member of the organization walks in without a code, unless the meeting is for invited people only."""
        meeting = await self._access.meeting(meeting_id)
        if await self._meeting_repository.get_participant(meeting_id, user_id) is not None:
            return meeting
        is_org_member = await self._organization_repository.get_org_member(meeting.org_id, user_id) is not None
        if meeting.invite_only or not is_org_member:
            raise PermissionDenied("Phiên họp này chỉ dành cho người được mời")
        await self._add_member(meeting_id, user_id)
        return meeting

    async def _add_member(self, meeting_id: str, user_id: str) -> None:
        if await self._meeting_repository.get_participant(meeting_id, user_id) is not None:
            return  # those already in may still come back to a finished meeting
        await self._access.open_meeting(meeting_id)
        await self._meeting_repository.add_participant(meeting_id, user_id, Role.MEMBER.value, None)
        await self._publish_participants(meeting_id)

    async def set_meet_url(self, meeting_id: str, user_id: str, meet_url: str | None) -> None:
        await self._access.manager(meeting_id, user_id)
        meeting = await self._access.meeting(meeting_id)
        await self._meeting_repository.update_meeting(meeting_id, meet_url=check_url(meet_url, meeting.platform))

    async def set_invite_only(self, meeting_id: str, user_id: str, invite_only: bool) -> None:
        """Closing the meeting keeps those already in it."""
        await self._access.manager(meeting_id, user_id)
        await self._access.open_meeting(meeting_id)
        await self._meeting_repository.update_meeting(meeting_id, invite_only=invite_only)

    async def set_schedule(self, meeting_id: str, user_id: str, scheduled_at: datetime | None) -> None:
        await self._access.manager(meeting_id, user_id)
        meeting = await self._access.meeting(meeting_id)
        if meeting.status != MeetingStatus.CREATED.value:
            raise Invalid("Phiên họp đã bắt đầu nên không đổi giờ được nữa")
        planned = validate_schedule(scheduled_at)
        await self._meeting_repository.update_meeting(meeting_id, scheduled_at=planned, reminded_at=None)

    async def start(self, meeting_id: str, user_id: str) -> None:
        await self._access.manager(meeting_id, user_id)
        meeting = await self._access.meeting(meeting_id)
        link = livekit_link(meeting_id) if meeting.platform == LIVEKIT else meeting.meet_url
        if not link:
            raise Invalid(f"Chưa có link {LABEL.get(meeting.platform, 'cuộc họp')} cho phiên họp này")
        if meeting.status in (MeetingStatus.BOT_JOINING.value, MeetingStatus.LIVE.value):
            raise Invalid("Phiên họp đang diễn ra")
        await self._pipeline.start(meeting_id, link)

    async def start_on_entry(self, meeting_id: str) -> None:
        """A LiveKit meeting is transcribed from when the first person enters its room; nobody has to press anything.

        One that failed is left to the host to start again, so that entering does not retry over and over."""
        meeting = await self._access.meeting(meeting_id)
        if meeting.platform != LIVEKIT or meeting.status != MeetingStatus.CREATED.value:
            return
        try:
            await self._pipeline.start(meeting_id, livekit_link(meeting_id))
        except Invalid as exc:  # somebody else was first, or it failed: the meeting shows which
            log.info("transcript of %s not started on entry: %s", meeting_id, exc)

    async def end(self, meeting_id: str, user_id: str) -> None:
        await self._access.manager(meeting_id, user_id)
        await self._pipeline.stop(meeting_id)

    async def set_role(self, meeting_id: str, actor_id: str, target_id: str, role: str) -> None:
        await self._access.host(meeting_id, actor_id)
        if role not in (Role.COHOST.value, Role.MEMBER.value):
            raise Invalid("Vai trò không hợp lệ")
        target = await self._meeting_repository.get_participant(meeting_id, target_id)
        if target is None:
            raise NotFound("Không tìm thấy người tham gia")
        if target.role == Role.HOST.value:
            raise Invalid("Không thể đổi vai trò của chủ trì")
        if is_guest(target.email):
            raise Invalid("Khách không làm đồng chủ trì được")
        await self._meeting_repository.update_participant(meeting_id, target_id, role=role)
        await self._publish_participants(meeting_id)

    async def set_display_lang(self, meeting_id: str, user_id: str, lang: str | None) -> None:
        await self._access.member(meeting_id, user_id)
        await self._meeting_repository.update_participant(meeting_id, user_id, display_lang=validate_lang(lang))

    async def participants(self, meeting_id: str) -> list[Participant]:
        return await self._meeting_repository.list_participants(meeting_id)

    async def _publish_participants(self, meeting_id: str) -> None:
        await self._bus.publish(meeting_topic(meeting_id), {"type": "participants.changed"})
