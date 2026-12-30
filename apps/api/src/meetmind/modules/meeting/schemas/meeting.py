from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from meetmind.modules.guest.models.guest import is_guest
from meetmind.modules.meeting.models.meeting import ListedMeeting, Meeting, MeetingStatus, Participant


class CreateBody(BaseModel):
    org_id: str
    title: str
    meet_url: str | None = None
    platform: str | None = None
    scheduled_at: datetime | None = None
    invite_only: bool = True
    audio_only: bool = False
    push_to_talk: bool = False
    same_room: bool = False


class JoinBody(BaseModel):
    invite_code: str


class UpdateBody(BaseModel):
    meet_url: str | None = None
    invite_only: bool | None = None
    scheduled_at: datetime | None = None


class LangBody(BaseModel):
    display_lang: str | None = None


class RoleBody(BaseModel):
    role: str


class InviteBody(BaseModel):
    emails: list[str] = Field(max_length=200)


def meeting_view(meeting: Meeting, role: str | None, is_live: bool | None = None) -> dict:
    can_manage = role in ("host", "cohost")
    return {
        "id": meeting.id,
        "org_id": meeting.org_id,
        "title": meeting.title,
        "status": meeting.status,
        "is_live": MeetingStatus(meeting.status).is_live if is_live is None else is_live,
        "meet_url": meeting.meet_url if role else None,
        "platform": meeting.platform,
        "invite_only": meeting.invite_only,
        "audio_only": meeting.audio_only,
        "push_to_talk": meeting.push_to_talk,
        "same_room": meeting.same_room,
        "invite_code": meeting.invite_code if can_manage else None,
        "scheduled_at": meeting.scheduled_at,
        "started_at": meeting.started_at,
        "ended_at": meeting.ended_at,
        "created_at": meeting.created_at,
        "role": role,
    }


def listed_view(listed: ListedMeeting) -> dict:
    match = listed.match
    return {
        **meeting_view(listed.meeting, listed.role, listed.is_live),
        "match": match and {"kind": match.kind, "text": match.text, "speaker": match.speaker},
    }


def participant_view(p: Participant, hide_email: bool = False) -> dict:
    email = "" if hide_email or is_guest(p.email) else p.email
    return {"user_id": p.user_id, "name": p.name, "email": email, "is_guest": is_guest(p.email), "role": p.role, "display_lang": p.display_lang}
