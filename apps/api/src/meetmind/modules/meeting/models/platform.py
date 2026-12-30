from __future__ import annotations

import re
from urllib.parse import urlparse

from meetmind.common.errors import Invalid

MEET = "meet"
ZOOM = "zoom"
LIVEKIT = "livekit"
PLATFORMS = (MEET, ZOOM, LIVEKIT)
LABEL = {MEET: "Google Meet", ZOOM: "Zoom", LIVEKIT: "LiveKit"}
_LIVEKIT_SCHEME = "livekit"


# Link phòng họp kèm thông tin để bot vào.
class MeetingLink(str):
    password: str | None = None    # mật khẩu phòng
    zak: str | None = None         # token Zoom để vào với quyền chủ phòng

    def __new__(cls, url: str, password: str | None = None, zak: str | None = None):
        link = super().__new__(cls, url)
        link.password = password
        link.zak = zak
        return link


def zoom_meeting_number(url: str | None) -> str | None:
    match = re.search(r"/j/(\d{9,12})", url or "")
    return match.group(1) if match else None


def livekit_room(meeting_id: str) -> str:
    return f"meetmind-{meeting_id}"


def livekit_link(meeting_id: str) -> str:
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
