"""The wording of every email the product sends."""
from __future__ import annotations

from datetime import date, datetime

from meetmind.common.dates import format_local
from meetmind.common.models import EmailMessage


def login_code_mail(email: str, code: str, ttl_minutes: int) -> EmailMessage:
    return EmailMessage(
        to=email,
        subject=f"Mã đăng nhập MeetMind: {code}",
        body=(
            f"Mã đăng nhập của bạn là: {code}\n\n"
            f"Mã có hiệu lực trong {ttl_minutes} phút và chỉ dùng được một lần.\n"
            "Nếu bạn không yêu cầu đăng nhập, hãy bỏ qua email này."
        ),
    )


def org_invite_mail(email: str, org_name: str, inviter: str, link: str, already_member: bool) -> EmailMessage:
    action = (
        f"{inviter} đã thêm bạn vào tổ chức \"{org_name}\" trên MeetMind."
        if already_member
        else f"{inviter} mời bạn tham gia tổ chức \"{org_name}\" trên MeetMind."
    )
    return EmailMessage(
        to=email,
        subject=f"Lời mời tham gia tổ chức {org_name}",
        body=f"{action}\n\nMở liên kết và đăng nhập bằng chính địa chỉ email này để tham gia:\n{link}\n",
    )


def meeting_invite_mail(email: str, meeting_title: str, inviter: str, link: str, scheduled_at: datetime | None = None) -> EmailMessage:
    planned = f"Thời gian: {format_local(scheduled_at)}\n\n" if scheduled_at else ""
    return EmailMessage(
        to=email,
        subject=f"Lời mời họp: {meeting_title}",
        body=(
            f"{inviter} mời bạn tham gia phiên họp \"{meeting_title}\" trên MeetMind.\n\n"
            f"{planned}"
            f"Mở liên kết và đăng nhập bằng chính địa chỉ email này:\n{link}\n"
        ),
    )


def meeting_reminder_mail(email: str, meeting_title: str, scheduled_at: datetime, link: str) -> EmailMessage:
    return EmailMessage(
        to=email,
        subject=f"Sắp họp: {meeting_title}",
        body=f"Phiên họp \"{meeting_title}\" bắt đầu lúc {format_local(scheduled_at)}.\n\nVào phòng tại:\n{link}\n",
    )


def task_reminder_mail(email: str, task: str, meeting_title: str, due_on: date, link: str) -> EmailMessage:
    return EmailMessage(
        to=email,
        subject=f"Việc sắp đến hạn: {task[:80]}",
        body=(
            f"Công việc \"{task}\" từ phiên họp \"{meeting_title}\" đến hạn ngày {due_on.strftime('%d/%m/%Y')}.\n\n"
            f"Xem và đánh dấu đã xong tại:\n{link}\n"
        ),
    )
