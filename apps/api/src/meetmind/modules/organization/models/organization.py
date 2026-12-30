from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


# Vai trò trong tổ chức.
class OrgRole(str, Enum):
    OWNER = "owner"      # chủ tổ chức
    ADMIN = "admin"      # quản trị
    MEMBER = "member"    # thành viên

    @property
    def can_manage(self) -> bool:
        return self in (OrgRole.OWNER, OrgRole.ADMIN)


# Một tổ chức.
class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    name: Mapped[str] = mapped_column(String(120))                                                    # tên
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc tạo


# Thành viên của tổ chức.
class OrgMember(Base):
    __tablename__ = "org_members"
    __allow_unmapped__ = True                                                                # có trường không phải cột
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)    # tổ chức nào
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)           # người nào
    role: Mapped[str] = mapped_column(String(16))                                            # một giá trị của OrgRole
    name: str = ""                                                                           # tên
    email: str = ""                                                                          # email


# Lời mời gửi tới email chưa từng đăng nhập.
class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    email: Mapped[str] = mapped_column(String(255), index=True)                                       # mời email nào
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)                   # mời vào tổ chức nào
    invited_by: Mapped[str] = mapped_column(String(32))                                               # người mời
    role: Mapped[str] = mapped_column(String(16), default="member")                                   # vai trò khi vào tổ chức
    meeting_id: Mapped[str | None] = mapped_column(String(32), default=None)                          # None: mời vào tổ chức; có giá trị: chỉ mời vào phiên đó
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc mời
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)       # lúc nhận lời, None: chưa


# Kết quả sau khi mời nhiều email.
@dataclass
class InviteResult:
    added: list[str] = field(default_factory=list)           # đã có tài khoản, được vào ngay
    invited: list[str] = field(default_factory=list)         # chưa có tài khoản, chờ đăng nhập lần đầu
    skipped: list[str] = field(default_factory=list)         # đã ở trong rồi
    email_failed: list[str] = field(default_factory=list)    # gửi email không được
