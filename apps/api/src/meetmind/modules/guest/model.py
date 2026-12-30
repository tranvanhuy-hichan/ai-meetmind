"""People who come in through the guest link: no account, one meeting."""
from dataclasses import dataclass
from enum import Enum


# ".invalid" is reserved: no mail server has it, so nobody can ever prove one of these addresses is theirs
GUEST_DOMAIN = "@guest.invalid"


def is_guest(email: str) -> bool:
    return email.strip().lower().endswith(GUEST_DOMAIN)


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
