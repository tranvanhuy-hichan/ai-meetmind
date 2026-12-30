from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from meetmind.common.errors import Invalid
from meetmind.common.mail import login_code_mail
from meetmind.common.ports import EmailSender
from meetmind.modules.auth.models.auth import LoginCode, User, VerifiedIdentity
from meetmind.modules.auth.repositories.auth import UserRepository
from meetmind.modules.guest.models.guest import is_guest
from meetmind.modules.organization.services.invitation import InvitationService
from meetmind.modules.organization.repositories.organization import OrganizationRepository

WRONG_CODE = "Mã không đúng hoặc đã hết hạn. Hãy yêu cầu mã mới"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LENGTH = 255
MAX_NAME_LENGTH = 120


class AuthService:
    def __init__(
        self,
        user_repository: UserRepository,
        organization_repository: OrganizationRepository,
        mailer: EmailSender,
        invitations: InvitationService,
        ttl_minutes: int = 10,
        resend_after_s: int = 30,
        max_attempts: int = 5,
        email_code_enabled: bool = True,
    ):
        self._user_repository = user_repository
        self._organization_repository = organization_repository
        self._mailer = mailer
        self._invitations = invitations
        self._ttl = ttl_minutes
        self._resend_after = resend_after_s
        self._max_attempts = max_attempts
        self.email_code_enabled = email_code_enabled

    async def request_code(self, email: str) -> str:
        self._require_email_code()
        email = normalize_email(email)
        now = datetime.now(timezone.utc)
        await self._check_not_just_sent(email, now)

        random_number = secrets.randbelow(10**6)
        code = f"{random_number:06d}"
        login_code = self._build_login_code(email, code, now)
        await self._user_repository.save_login_code(login_code)

        message = login_code_mail(email, code, self._ttl)
        await self._mailer.send(message)
        return code

    async def verify(self, email: str, code: str, name: str | None) -> User:
        self._require_email_code()
        email = normalize_email(email)
        stored_code = await self._find_unexpired_code(email)
        await self._check_code(email, stored_code, code)

        await self._user_repository.delete_login_code(email)
        return await self._sign_in(email, name)

    async def sign_in_with_identity(self, identity: VerifiedIdentity) -> User:
        email = normalize_email(identity.email)
        return await self._sign_in(email, identity.name)

    def _require_email_code(self) -> None:
        if not self.email_code_enabled:
            raise Invalid("Đăng nhập bằng mã email đã tắt. Hãy đăng nhập bằng Google")

    async def _check_not_just_sent(self, email: str, now: datetime) -> None:
        existing_code = await self._user_repository.get_login_code(email)
        if existing_code is None:
            return
        time_since_sent = now - _as_aware(existing_code.created_at)
        if time_since_sent.total_seconds() < self._resend_after:
            raise Invalid("Vừa gửi mã xong, vui lòng đợi ít giây rồi thử lại")

    def _build_login_code(self, email: str, code: str, now: datetime) -> LoginCode:
        salt = secrets.token_hex(8)
        code_hash = _hash(code, salt)
        expires_at = now + timedelta(minutes=self._ttl)
        return LoginCode(
            email=email,
            code_hash=f"{salt}${code_hash}",
            expires_at=expires_at,
            created_at=now,
        )

    async def _find_unexpired_code(self, email: str) -> LoginCode:
        stored_code = await self._user_repository.get_login_code(email)
        if stored_code is None:
            raise Invalid(WRONG_CODE)
        if _as_aware(stored_code.expires_at) < datetime.now(timezone.utc):
            raise Invalid(WRONG_CODE)
        return stored_code

    async def _check_code(self, email: str, stored_code: LoginCode, code: str) -> None:
        salt, expected_hash = stored_code.code_hash.split("$")
        typed_code = (code or "").strip()
        given_hash = _hash(typed_code, salt)
        if not hmac.compare_digest(given_hash, expected_hash):
            await self._count_wrong_attempt(email, stored_code.attempts)

    async def _count_wrong_attempt(self, email: str, previous_attempts: int) -> None:
        await self._user_repository.bump_login_attempts(email)
        if previous_attempts + 1 >= self._max_attempts:
            await self._user_repository.delete_login_code(email)
            raise Invalid("Nhập sai quá nhiều lần. Hãy yêu cầu mã mới")
        raise Invalid(WRONG_CODE)

    async def _sign_in(self, email: str, name: str | None) -> User:
        user = await self._organization_repository.get_user_by_email(email)
        if user is None:
            display_name = (name or "").strip()
            if not display_name:
                display_name = email.split("@")[0]
            user = await self._user_repository.create_user(email, display_name[:MAX_NAME_LENGTH])
        await self._invitations.accept_pending(user)
        return user


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    looks_like_email = _EMAIL.match(email) is not None
    is_too_long = len(email) > MAX_EMAIL_LENGTH
    if not looks_like_email or is_too_long or is_guest(email):
        raise Invalid("Địa chỉ email không hợp lệ")
    return email


def _hash(code: str, salt: str) -> str:
    salted_code = f"{salt}:{code}".encode()
    return hashlib.sha256(salted_code).hexdigest()


def _as_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value
