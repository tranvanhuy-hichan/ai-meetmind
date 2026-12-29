"""Which meeting platform a link belongs to. Google Meet and Zoom rooms live elsewhere and are
reached by a link; a LiveKit room belongs to MeetMind and only exists for the meeting it was made for."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from meetmind.domain.errors import Invalid

MEET = "meet"
ZOOM = "zoom"
LIVEKIT = "livekit"
PLATFORMS = (MEET, ZOOM, LIVEKIT)
LABEL = {MEET: "Google Meet", ZOOM: "Zoom", LIVEKIT: "LiveKit"}
_LIVEKIT_SCHEME = "livekit"


class MeetingLink(str):
    """A meeting URL that can carry the passcode of the meeting it was created with (Zoom's own link only holds it
    encrypted, which the embedded client cannot use)."""

    password: str | None = None
    zak: str | None = None  # the host's Zoom token, so the embedded client can join as host

    def __new__(cls, url: str, password: str | None = None, zak: str | None = None):
        link = super().__new__(cls, url)
        link.password = password
        link.zak = zak
        return link


def zoom_meeting_number(url: str | None) -> str | None:
    match = re.search(r"/j/(\d{9,12})", url or "")
    return match.group(1) if match else None


def livekit_room(meeting_id: str) -> str:
    """The prefix keeps our rooms apart from those of other applications in the same LiveKit project."""
    return f"meetmind-{meeting_id}"


def livekit_link(meeting_id: str) -> str:
    """Internal address handed to the bot. It is never shown to people and never stored."""
    return f"{_LIVEKIT_SCHEME}://{livekit_room(meeting_id)}"


def detect_platform(url: str | None) -> str | None:
    parsed = urlparse(url or "")
    if parsed.scheme == _LIVEKIT_SCHEME:
        return LIVEKIT
    host = (parsed.hostname or "").lower()
    if host == "meet.google.com":
        return MEET
    if host in ("zoom.us", "zoom.com") or host.endswith((".zoom.us", ".zoom.com")):
        return ZOOM
    return None


def validate_platform(platform: str | None) -> str:
    platform = platform or MEET
    if platform not in PLATFORMS:
        raise Invalid(f"Nền tảng họp không được hỗ trợ: {platform}")
    return platform


def check_url(url: str | None, platform: str) -> str | None:
    url = (url or "").strip()
    if not url:
        return None
    if platform == LIVEKIT:
        raise Invalid("Phòng LiveKit do MeetMind tạo sẵn, không dùng link ngoài")
    if not url.startswith("https://"):
        raise Invalid("Link cuộc họp phải bắt đầu bằng https://")
    if detect_platform(url) != platform:
        raise Invalid(f"Đây không phải link {LABEL[platform]}")
    return url
