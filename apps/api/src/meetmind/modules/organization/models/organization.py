from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


# Vai trò trong tổ chức.
class OrgRole(str, Enum):
    OWNER = "owner"      # chủ tổ chức
    ADMIN = "admin"      # quản trị
    MEMBER = "member"    # thành viên

    @property
    def can_manage(self) -> bool:
        return self in (OrgRole.OWNER, OrgRole.ADMIN)


# Một tổ chức.
@dataclass
class Organization:
    id: str                               # mã riêng
    name: str                             # tên
    created_at: datetime | None = None    # lúc tạo


# Thành viên của tổ chức.
@dataclass
class OrgMember:
    org_id: str        # tổ chức nào
    user_id: str       # người nào
    role: str          # một giá trị của OrgRole
    name: str = ""     # tên
    email: str = ""    # email


# Lời mời gửi tới email chưa từng đăng nhập.
@dataclass
class Invitation:
    id: str                                # mã riêng
    email: str                             # mời email nào
    org_id: str                            # mời vào tổ chức nào
    invited_by: str                        # người mời
    role: str = "member"                   # vai trò khi vào tổ chức
    meeting_id: str | None = None          # None: mời vào tổ chức; có giá trị: chỉ mời vào phiên đó
    created_at: datetime | None = None     # lúc mời
    accepted_at: datetime | None = None    # lúc nhận lời, None: chưa


# Kết quả sau khi mời nhiều email.
@dataclass
class InviteResult:
    added: list[str] = field(default_factory=list)           # đã có tài khoản, được vào ngay
    invited: list[str] = field(default_factory=list)         # chưa có tài khoản, chờ đăng nhập lần đầu
    skipped: list[str] = field(default_factory=list)         # đã ở trong rồi
    email_failed: list[str] = field(default_factory=list)    # gửi email không được
