from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, false, true
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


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
class Meeting(Base):
    __tablename__ = "meetings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)                   # thuộc tổ chức nào
    title: Mapped[str] = mapped_column(String(255))                                                   # tên phiên
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))                                     # người tạo
    invite_code: Mapped[str] = mapped_column(String(16), unique=True, index=True)                     # mã mời để vào
    meet_url: Mapped[str | None] = mapped_column(String(500), default=None)                           # link phòng Meet, Zoom hoặc LiveKit
    platform: Mapped[str] = mapped_column(String(12), default="meet", server_default="meet")          # meet | zoom | livekit
    invite_only: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())           # False: thành viên tổ chức thấy phiên đang họp và vào không cần mã
    audio_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())          # chỉ LiveKit: không ai bật camera
    push_to_talk: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())        # chỉ LiveKit: giữ nút mới nói được
    same_room: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())           # chỉ LiveKit: ngồi chung phòng, chỉ lấy micro to nhất
    zoom_password: Mapped[str | None] = mapped_column(String(64), default=None)                       # mật khẩu phòng Zoom
    zoom_zak: Mapped[str | None] = mapped_column(Text, default=None)                                  # token bí mật của chủ phòng Zoom, không gửi cho người khác
    zoom_zak_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)       # lúc lấy token đó
    zoom_host_id: Mapped[str | None] = mapped_column(String(32), default=None)                        # người dùng sở hữu tài khoản Zoom đó
    status: Mapped[str] = mapped_column(String(24), default=MeetingStatus.CREATED.value)              # một giá trị của MeetingStatus
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)      # giờ hẹn
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)       # lúc đã gửi email nhắc
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)        # lúc bắt đầu
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)          # lúc kết thúc
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc tạo
    search_text: Mapped[str | None] = mapped_column(Text, default=None)                               # tên phiên đã bỏ dấu, để tìm kiếm


# Một người trong một phiên họp.
class Participant(Base):
    __tablename__ = "participants"
    __allow_unmapped__ = True                                                               # có trường không phải cột
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), primary_key=True)    # phiên nào
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)          # người nào
    role: Mapped[str] = mapped_column(String(16))                                           # một giá trị của Role
    display_lang: Mapped[str | None] = mapped_column(String(8), default=None)               # ngôn ngữ muốn đọc phụ đề, None: bản gốc
    name: str = ""                                                                          # tên
    email: str = ""                                                                         # email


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
