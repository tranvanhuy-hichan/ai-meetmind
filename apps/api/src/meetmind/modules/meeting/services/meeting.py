from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from meetmind.common.dates import as_utc
from meetmind.common.errors import Invalid, NotFound, PermissionDenied
from meetmind.common.languages import LANGUAGES
from meetmind.common.mail import meeting_invite_mail
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.guest.models.guest import is_guest
from meetmind.modules.live.services.pipeline import LivePipeline
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.meeting.models.meeting import Meeting, MeetingStatus, Participant, Role
from meetmind.modules.meeting.models.platform import (
    LABEL,
    LIVEKIT,
    check_url,
    detect_platform,
    livekit_link,
    validate_platform,
)
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.organization.services.invitation import InvitationService
from meetmind.modules.organization.models.organization import InviteResult
from meetmind.modules.organization.repositories.organization import OrganizationRepository
from meetmind.modules.organization.services.organization import clean_emails, login_link

log = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 200    # the column holds 255


class MeetingService:
    def __init__(
        self,
        organization_repository: OrganizationRepository,
        meeting_repository: MeetingRepository,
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
        self._check_title(title)
        org_member = await self._organization_repository.get_org_member(org_id, owner_id)
        if org_member is None:
            raise PermissionDenied("Bạn không thuộc tổ chức này")

        if not platform:
            platform = detect_platform(meet_url)
        platform = validate_platform(platform)
        checked_url = check_url(meet_url, platform)
        checked_schedule = validate_schedule(scheduled_at)

        # the room modes mean nothing to Meet and Zoom, whose clients we do not control
        if platform != LIVEKIT:
            audio_only = False
            push_to_talk = False
            same_room = False

        meeting = await self._meeting_repository.create_meeting(
            org_id,
            owner_id,
            title,
            checked_url,
            checked_schedule,
            platform,
            invite_only,
            audio_only=audio_only,
            push_to_talk=push_to_talk,
            same_room=same_room,
        )
        await self._meeting_repository.add_participant(meeting.id, owner_id, Role.HOST.value, None)
        return meeting

    async def invite_by_email(self, meeting_id: str, actor_id: str, emails: list[str]) -> InviteResult:
        actor = await self._access.require_manager(meeting_id, actor_id)
        meeting = await self._access.get_open_meeting(meeting_id)
        cleaned_emails = clean_emails(emails)

        result = InviteResult()
        for email in cleaned_emails:
            user = await self._organization_repository.get_user_by_email(email)
            if user is None:
                is_new = await self._invite_new_email(meeting_id, meeting.org_id, actor_id, email, result)
            else:
                is_new = await self._add_invited_user(meeting_id, user.id, email, result)
            if not is_new:
                result.skipped.append(email)
                continue
            await self._send_invite_mail(meeting_id, meeting, actor.name, email, result)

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
        meeting = await self._access.get_meeting(meeting_id)
        participant = await self._meeting_repository.get_participant(meeting_id, user_id)
        if participant is not None:
            return meeting
        org_member = await self._organization_repository.get_org_member(meeting.org_id, user_id)
        if meeting.invite_only or org_member is None:
            raise PermissionDenied("Phiên họp này chỉ dành cho người được mời")
        await self._add_member(meeting_id, user_id)
        return meeting

    async def set_meet_url(self, meeting_id: str, user_id: str, meet_url: str | None) -> None:
        await self._access.require_manager(meeting_id, user_id)
        meeting = await self._access.get_meeting(meeting_id)
        checked_url = check_url(meet_url, meeting.platform)
        await self._meeting_repository.set_meet_url(meeting_id, checked_url)

    async def set_invite_only(self, meeting_id: str, user_id: str, invite_only: bool) -> None:
        await self._access.require_manager(meeting_id, user_id)
        await self._access.get_open_meeting(meeting_id)
        await self._meeting_repository.set_invite_only(meeting_id, invite_only)

    async def set_schedule(self, meeting_id: str, user_id: str, scheduled_at: datetime | None) -> None:
        await self._access.require_manager(meeting_id, user_id)
        meeting = await self._access.get_meeting(meeting_id)
        if meeting.status != MeetingStatus.CREATED.value:
            raise Invalid("Phiên họp đã bắt đầu nên không đổi giờ được nữa")
        planned = validate_schedule(scheduled_at)
        await self._meeting_repository.reschedule(meeting_id, planned)

    async def start(self, meeting_id: str, user_id: str) -> None:
        await self._access.require_manager(meeting_id, user_id)
        meeting = await self._access.get_meeting(meeting_id)
        if meeting.platform == LIVEKIT:
            link = livekit_link(meeting_id)
        else:
            link = meeting.meet_url
        if not link:
            platform_name = LABEL.get(meeting.platform, "cuộc họp")
            raise Invalid(f"Chưa có link {platform_name} cho phiên họp này")
        if meeting.status in (MeetingStatus.BOT_JOINING.value, MeetingStatus.LIVE.value):
            raise Invalid("Phiên họp đang diễn ra")
        await self._pipeline.start(meeting_id, link)

    async def start_on_entry(self, meeting_id: str) -> None:
        meeting = await self._access.get_meeting(meeting_id)
        if meeting.platform != LIVEKIT:
            return
        if meeting.status != MeetingStatus.CREATED.value:
            return
        try:
            link = livekit_link(meeting_id)
            await self._pipeline.start(meeting_id, link)
        except Invalid as error:    # somebody else was first, or it failed: the meeting shows which
            log.info("transcript of %s not started on entry: %s", meeting_id, error)

    async def end(self, meeting_id: str, user_id: str) -> None:
        await self._access.require_manager(meeting_id, user_id)
        await self._pipeline.stop(meeting_id)

    async def set_role(self, meeting_id: str, actor_id: str, target_id: str, role: str) -> None:
        await self._access.require_host(meeting_id, actor_id)
        if role not in (Role.COHOST.value, Role.MEMBER.value):
            raise Invalid("Vai trò không hợp lệ")
        target = await self._meeting_repository.get_participant(meeting_id, target_id)
        if target is None:
            raise NotFound("Không tìm thấy người tham gia")
        if target.role == Role.HOST.value:
            raise Invalid("Không thể đổi vai trò của chủ trì")
        if is_guest(target.email):
            raise Invalid("Khách không làm đồng chủ trì được")
        await self._meeting_repository.set_participant_role(meeting_id, target_id, role)
        await self._publish_participants(meeting_id)

    async def set_display_lang(self, meeting_id: str, user_id: str, lang: str | None) -> None:
        await self._access.require_member(meeting_id, user_id)
        checked_lang = validate_lang(lang)
        await self._meeting_repository.set_participant_language(meeting_id, user_id, checked_lang)

    async def participants(self, meeting_id: str) -> list[Participant]:
        return await self._meeting_repository.list_participants(meeting_id)

    @staticmethod
    def _check_title(title: str) -> None:
        if not title:
            raise Invalid("Tên phiên họp không được để trống")
        if len(title) > MAX_TITLE_LENGTH:
            raise Invalid(f"Tên phiên họp dài tối đa {MAX_TITLE_LENGTH} ký tự")

    async def _invite_new_email(
        self, meeting_id: str, org_id: str, actor_id: str, email: str, result: InviteResult
    ) -> bool:
        is_new_invitation = await self._invitations.remember(email, org_id, actor_id, Role.MEMBER.value, meeting_id)
        if not is_new_invitation:
            return False
        result.invited.append(email)
        return True

    async def _add_invited_user(self, meeting_id: str, user_id: str, email: str, result: InviteResult) -> bool:
        participant = await self._meeting_repository.get_participant(meeting_id, user_id)
        if participant is not None:
            return False
        await self._meeting_repository.add_participant(meeting_id, user_id, Role.MEMBER.value, None)
        result.added.append(email)
        return True

    async def _send_invite_mail(
        self, meeting_id: str, meeting: Meeting, actor_name: str, email: str, result: InviteResult
    ) -> None:
        link = login_link(self._app_url, email, f"/meetings/{meeting_id}")
        mail = meeting_invite_mail(email, meeting.title, actor_name, link, meeting.scheduled_at)
        await self._invitations.notify(mail, result)

    async def _publish_participants(self, meeting_id: str) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, {"type": "participants.changed"})

    async def _add_member(self, meeting_id: str, user_id: str) -> None:
        participant = await self._meeting_repository.get_participant(meeting_id, user_id)
        if participant is not None:
            return    # those already in may still come back to a finished meeting
        await self._access.get_open_meeting(meeting_id)
        await self._meeting_repository.add_participant(meeting_id, user_id, Role.MEMBER.value, None)
        await self._publish_participants(meeting_id)


def validate_schedule(scheduled_at: datetime | None) -> datetime | None:
    if scheduled_at is None:
        return None
    moment = as_utc(scheduled_at)
    earliest_allowed = datetime.now(timezone.utc) - timedelta(minutes=5)
    if moment < earliest_allowed:
        raise Invalid("Giờ họp đã qua, hãy chọn giờ khác")
    return moment


def validate_lang(lang: str | None) -> str | None:
    if lang in (None, "", "orig"):
        return None
    if lang not in LANGUAGES:
        raise Invalid(f"Ngôn ngữ không được hỗ trợ: {lang}")
    return lang
