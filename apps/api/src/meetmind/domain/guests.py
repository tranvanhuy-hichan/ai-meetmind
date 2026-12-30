"""People who come in through the guest link: no account, one meeting."""

# ".invalid" is reserved: no mail server has it, so nobody can ever prove one of these addresses is theirs
GUEST_DOMAIN = "@guest.invalid"


def is_guest(email: str) -> bool:
    return email.strip().lower().endswith(GUEST_DOMAIN)
