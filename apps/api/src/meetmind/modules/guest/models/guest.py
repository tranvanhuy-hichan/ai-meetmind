from datetime import datetime
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from meetmind.common.database import Base, utc_now


# ".invalid" is reserved: no mail server has it, so nobody can ever prove one of these addresses is theirs
GUEST_DOMAIN = "@guest.invalid"


def is_guest(email: str) -> bool:
    return email.strip().lower().endswith(GUEST_DOMAIN)


# Trạng thái của người xin vào bằng mã QR.
class GuestStatus(str, Enum):
    PENDING = "pending"      # đang chờ chủ trì
    APPROVED = "approved"    # được vào
    REJECTED = "rejected"    # bị từ chối


# Một lần khách xin vào phòng.
class GuestRequest(Base):
    __tablename__ = "guest_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)                                     # mã riêng
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), index=True)                    # xin vào phiên nào
    name: Mapped[str] = mapped_column(String(120))                                                    # tên khách tự nhập
    secret_hash: Mapped[str] = mapped_column(String(64))                                              # bản băm của mã bí mật để khách hỏi kết quả
    status: Mapped[str] = mapped_column(String(12), default=GuestStatus.PENDING.value)                # một giá trị của GuestStatus
    user_id: Mapped[str | None] = mapped_column(String(32), default=None)                             # tài khoản tạm, có sau khi được duyệt
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default_factory=utc_now)    # lúc xin vào


# Mã QR đang mở của một phiên họp.
class GuestLink(Base):
    __tablename__ = "guest_links"
    meeting_id: Mapped[str] = mapped_column(ForeignKey("meetings.id"), primary_key=True)    # phiên nào
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)                  # mã trong QR
