"""Domain models. Plain dataclasses: no framework or infrastructure imports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum


class MeetingStatus(str, Enum):
    CREATED = "created"
    BOT_JOINING = "bot_joining"
    LIVE = "live"
    ENDED = "ended"
    PROCESSING = "processing"
    READY = "ready"
    BOT_FAILED = "bot_failed"

    @property
    def is_over(self) -> bool:
        return self in (MeetingStatus.ENDED, MeetingStatus.PROCESSING, MeetingStatus.READY)

    @property
    def is_live(self) -> bool:
        return self in (MeetingStatus.BOT_JOINING, MeetingStatus.LIVE)


class Role(str, Enum):
    HOST = "host"
    COHOST = "cohost"
    MEMBER = "member"

    @property
    def can_manage(self) -> bool:
        return self in (Role.HOST, Role.COHOST)


class OrgRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"

    @property
    def can_manage(self) -> bool:
        return self in (OrgRole.OWNER, OrgRole.ADMIN)


@dataclass
class User:
    id: str
    email: str
    name: str


@dataclass
class Organization:
    id: str
    name: str
    created_at: datetime | None = None


@dataclass
class OrgMember:
    org_id: str
    user_id: str
    role: str
    name: str = ""
    email: str = ""


@dataclass
class Invitation:
    """An invitation sent to an email address that has not signed in yet.

    meeting_id None: invitation to the organization (with org role `role`).
    meeting_id set: invitation to that meeting only (the person joins as a guest member)."""

    id: str
    email: str
    org_id: str
    invited_by: str
    role: str = "member"
    meeting_id: str | None = None
    created_at: datetime | None = None
    accepted_at: datetime | None = None


@dataclass
class LoginCode:
    email: str
    code_hash: str
    expires_at: datetime
    created_at: datetime
    attempts: int = 0


@dataclass
class EmailMessage:
    to: str
    subject: str
    body: str


@dataclass
class Meeting:
    id: str
    org_id: str
    title: str
    owner_id: str
    invite_code: str
    meet_url: str | None = None
    platform: str = "meet"
    invite_only: bool = True  # False: members of the organization see it while it is live and may join without a code
    audio_only: bool = False  # LiveKit only: nobody sends a camera
    push_to_talk: bool = False  # LiveKit only: microphones are closed except while their button is held
    same_room: bool = False  # LiveKit only: a device each in one physical room; only the loudest microphone counts
    zoom_password: str | None = None
    zoom_zak: str | None = None  # secret: never put it in a response for anyone but the host it belongs to
    zoom_zak_at: datetime | None = None
    zoom_host_id: str | None = None  # the MeetMind user whose Zoom account the token belongs to
    status: str = MeetingStatus.CREATED.value
    scheduled_at: datetime | None = None
    reminded_at: datetime | None = None  # when the email about the coming start was sent
    started_at: datetime | None = None
    ended_at: datetime | None = None
    created_at: datetime | None = None


@dataclass
class Participant:
    meeting_id: str
    user_id: str
    role: str
    display_lang: str | None = None
    name: str = ""
    email: str = ""


@dataclass
class Document:
    id: str
    meeting_id: str
    uploader_id: str
    name: str
    mime: str
    size: int
    original_key: str
    pdf_key: str
    page_count: int
    allow_download: bool = False
    order_idx: int = 0
    created_at: datetime | None = None


@dataclass
class Segment:
    id: str
    meeting_id: str
    speaker: str
    start_ms: int
    end_ms: int
    text: str
    lang: str = ""
    participant_id: str | None = None
    is_final: bool = True
    source: str = ""
    spoken_at_ms: int | None = None  # wall clock, to find the sentence in a recording


@dataclass
class Answer:
    """An answer about a meeting, with the sentences it was taken from."""

    text: str
    sources: list[Segment] = field(default_factory=list)


class GuestStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass
class GuestRequest:
    """Somebody at the door: they scanned the code and wait for the host."""

    id: str
    meeting_id: str
    name: str
    secret_hash: str
    status: str = GuestStatus.PENDING.value
    user_id: str | None = None


@dataclass
class Translation:
    segment_id: str
    target_lang: str
    text: str
    model: str = ""


@dataclass
class MeetingEvent:
    type: str  # joined | waiting | recorded (detail: path of the audio) | failed | ended
    detail: str = ""


class RecordingStatus(str, Enum):
    RECORDING = "recording"
    SAVING = "saving"
    READY = "ready"
    FAILED = "failed"


@dataclass
class Recording:
    """The sound of a meeting, from when someone pressed record until they stopped it."""

    id: str
    meeting_id: str
    status: str
    started_at: datetime
    duration_ms: int = 0
    size: int = 0


@dataclass
class Decision:
    text: str
    evidence_segment_id: str | None = None


@dataclass
class ActionItem:
    task: str
    owner: str = ""
    due_date: str = ""
    evidence_segment_id: str | None = None
    id: str = ""  # of the task that follows it; empty until the minutes are saved


@dataclass
class Minutes:
    summary: str = ""
    topics: list[str] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)


@dataclass
class MinutesRecord:
    meeting_id: str
    minutes: Minutes
    status: str = "draft"  # draft | final
    updated_at: datetime | None = None


@dataclass
class ProcessedDocument:
    pdf: bytes
    page_count: int


@dataclass
class VerifiedIdentity:
    """Who an external identity provider says the person is. `email` is always verified by the provider."""

    email: str
    name: str = ""


@dataclass
class Connection:
    """One open browser tab in a meeting."""

    conn_id: str
    meeting_id: str
    user_id: str
    name: str
    lang: str | None = None  # None = show original, no translation


@dataclass
class RaisedHand:
    user_id: str
    name: str
    raised_at: float


@dataclass
class PresenterState:
    user_id: str
    name: str
    position: dict | None = None
    seq: int = 0


@dataclass
class ChatMessage:
    id: str
    meeting_id: str
    user_id: str
    name: str
    text: str
    created_at: datetime


@dataclass
class Poll:
    """A question put to everybody in a meeting. Only totals leave the server, never who chose what."""

    id: str
    meeting_id: str
    question: str
    options: list[str]
    is_multiple: bool
    created_at: datetime
    closed_at: datetime | None = None
    revision: int = 0  # grows with every change, so that a late event never replaces a newer result
    votes: list[int] = field(default_factory=list)  # one total per option
    voter_count: int = 0


@dataclass
class Task:
    """An action item of some minutes, followed until it is done."""

    id: str
    meeting_id: str
    task: str
    owner: str = ""  # as written in the minutes
    owner_id: str | None = None  # the participant it names, when that is clear
    due_date: str = ""  # as said in the meeting
    due_on: date | None = None  # the day it stands for, when that is clear
    position: int = 0
    is_done: bool = False


@dataclass
class ListedTask:
    task: Task
    meeting_title: str
    role: str  # of the reader, in that meeting


class MeetingFilter(str, Enum):
    ALL = "all"
    LIVE = "live"
    UPCOMING = "upcoming"
    READY = "ready"
    RECENT = "recent"  # neither live nor upcoming


@dataclass
class MeetingQuery:
    user_id: str
    show: MeetingFilter = MeetingFilter.ALL
    org_id: str | None = None
    text: str = ""  # folded; empty = no search
    text_org_ids: list[str] = field(default_factory=list)  # organizations whose name matches the text
    occupied_ids: list[str] = field(default_factory=list)  # LiveKit rooms with people inside: live as well
    page: int = 1
    page_size: int = 12


@dataclass
class TextMatch:
    """Where a search found its words, when not in the title."""

    kind: str  # transcript | minutes
    text: str
    speaker: str = ""


@dataclass
class ListedMeeting:
    meeting: Meeting
    role: str | None  # None: may join, has not yet
    is_live: bool
    match: TextMatch | None = None


@dataclass
class MeetingPage:
    items: list[ListedMeeting]
    counts: dict[str, int]  # per MeetingFilter, for the same organization and search


@dataclass
class Page:
    items: list
    total: int
