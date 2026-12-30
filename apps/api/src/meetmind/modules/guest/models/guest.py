from dataclasses import dataclass
from enum import Enum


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
@dataclass
class GuestRequest:
    id: str                                    # mã riêng
    meeting_id: str                            # xin vào phiên nào
    name: str                                  # tên khách tự nhập
    secret_hash: str                           # bản băm của mã bí mật để khách hỏi kết quả
    status: str = GuestStatus.PENDING.value    # một giá trị của GuestStatus
    user_id: str | None = None                 # tài khoản tạm, có sau khi được duyệt
