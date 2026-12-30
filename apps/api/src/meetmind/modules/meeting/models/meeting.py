from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


# Trạng thái phiên họp.
class MeetingStatus(str, Enum):
    CREATED = "created"            # mới tạo
    BOT_JOINING = "bot_joining"    # bot đang vào phòng
    LIVE = "live"                  # đang họp
    ENDED = "ended"                # vừa kết thúc
    PROCESSING = "processing"      # đang viết biên bản
    READY = "ready"                # đã có biên bản
    BOT_FAILED = "bot_failed"      # bot không vào được

    @property
    def is_over(self) -> bool:
        return self in (MeetingStatus.ENDED, MeetingStatus.PROCESSING, MeetingStatus.READY)

    @property
    def is_live(self) -> bool:
        return self in (MeetingStatus.BOT_JOINING, MeetingStatus.LIVE)


# Vai trò trong một phiên họp.
class Role(str, Enum):
    HOST = "host"        # chủ trì
    COHOST = "cohost"    # đồng chủ trì
    MEMBER = "member"    # người dự

    @property
    def can_manage(self) -> bool:
        return self in (Role.HOST, Role.COHOST)


# Một phiên họp.
@dataclass
class Meeting:
    id: str                                      # mã riêng
    org_id: str                                  # thuộc tổ chức nào
    title: str                                   # tên phiên
    owner_id: str                                # người tạo
    invite_code: str                             # mã mời để vào
    meet_url: str | None = None                  # link phòng Meet, Zoom hoặc LiveKit
    platform: str = "meet"                       # meet | zoom | livekit
    invite_only: bool = True                     # False: thành viên tổ chức thấy phiên đang họp và vào không cần mã
    audio_only: bool = False                     # chỉ LiveKit: không ai bật camera
    push_to_talk: bool = False                   # chỉ LiveKit: giữ nút mới nói được
    same_room: bool = False                      # chỉ LiveKit: ngồi chung phòng, chỉ lấy micro to nhất
    zoom_password: str | None = None             # mật khẩu phòng Zoom
    zoom_zak: str | None = None                  # token bí mật của chủ phòng Zoom, không gửi cho người khác
    zoom_zak_at: datetime | None = None          # lúc lấy token đó
    zoom_host_id: str | None = None              # người dùng sở hữu tài khoản Zoom đó
    status: str = MeetingStatus.CREATED.value    # một giá trị của MeetingStatus
    scheduled_at: datetime | None = None         # giờ hẹn
    reminded_at: datetime | None = None          # lúc đã gửi email nhắc
    started_at: datetime | None = None           # lúc bắt đầu
    ended_at: datetime | None = None             # lúc kết thúc
    created_at: datetime | None = None           # lúc tạo


# Một người trong một phiên họp.
@dataclass
class Participant:
    meeting_id: str                    # phiên nào
    user_id: str                       # người nào
    role: str                          # một giá trị của Role
    display_lang: str | None = None    # ngôn ngữ muốn đọc phụ đề, None: bản gốc
    name: str = ""                     # tên
    email: str = ""                    # email


# Bộ lọc danh sách phiên họp.
class MeetingFilter(str, Enum):
    ALL = "all"              # tất cả
    LIVE = "live"            # đang họp
    UPCOMING = "upcoming"    # sắp họp
    READY = "ready"          # có biên bản
    RECENT = "recent"        # không đang họp và không sắp họp


# Điều kiện tìm phiên họp.
@dataclass
class MeetingQuery:
    user_id: str                                             # ai đang tìm
    show: MeetingFilter = MeetingFilter.ALL                  # đang chọn bộ lọc nào
    org_id: str | None = None                                # chỉ trong tổ chức này
    text: str = ""                                           # từ khóa đã bỏ dấu, rỗng: không tìm
    text_org_ids: list[str] = field(default_factory=list)    # tổ chức có tên khớp từ khóa
    occupied_ids: list[str] = field(default_factory=list)    # phòng LiveKit đang có người, tính là đang họp
    page: int = 1                                            # trang số
    page_size: int = 12                                      # số phiên mỗi trang


# Chỗ khớp từ khóa.
@dataclass
class TextMatch:
    kind: str            # transcript | minutes
    text: str            # dòng khớp
    speaker: str = ""    # người nói, nếu là lời nói


# Một dòng trong danh sách phiên.
@dataclass
class ListedMeeting:
    meeting: Meeting                  # phiên họp
    role: str | None                  # vai trò của người xem, None: chưa tham gia
    is_live: bool                     # đang họp
    match: TextMatch | None = None    # chỗ khớp khi tìm kiếm


# Một trang danh sách phiên.
@dataclass
class MeetingPage:
    items: list[ListedMeeting]    # các phiên trong trang
    counts: dict[str, int]        # số phiên theo từng bộ lọc
