from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone

from meetmind.common.errors import Invalid
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.video_room.ports.video_room import MeetRooms
from meetmind.modules.meeting.repositories.meeting import MeetingRepository


class MeetRoomService:
    def __init__(
        self,
        meeting_repository: MeetingRepository,
        access: AccessService,
        rooms: MeetRooms,
        secret: str,
        ttl_s: int = 600,
    ):
        self._meeting_repository = meeting_repository
        self._access = access
        self._rooms = rooms
        self._secret = secret.encode()
        self._ttl = ttl_s

    async def begin(self, meeting_id: str, user_id: str, host_only: bool = False) -> str:
        await self._access.require_manager(meeting_id, user_id)
        expires_at = int(time.time()) + self._ttl
        payload = {"m": meeting_id, "u": user_id, "e": expires_at}
        if host_only:
            payload["h"] = 1
        state = self._sign(payload)
        return self._rooms.authorize_url(state)

    async def complete(self, state: str, code: str) -> str:
        payload = self._verify(state)
        meeting_id = payload["m"]
        user_id = payload["u"]
        await self._access.require_manager(meeting_id, user_id)    # still allowed to manage it
        if payload.get("h"):
            await self._save_host_token(meeting_id, user_id, code)
        else:
            await self._create_room(meeting_id, user_id, code)
        return meeting_id

    def _sign(self, payload: dict) -> str:
        text = json.dumps(payload, separators=(",", ":"))
        encoded = base64.urlsafe_b64encode(text.encode())
        body = encoded.decode().rstrip("=")
        signature = self._mac(body)
        return f"{body}.{signature}"

    def _mac(self, body: str) -> str:
        digest = hmac.new(self._secret, body.encode(), hashlib.sha256)
        return digest.hexdigest()

    def _verify(self, state: str) -> dict:
        try:
            body, signature = state.rsplit(".", 1)
            expected_signature = self._mac(body)
            if not hmac.compare_digest(signature, expected_signature):
                raise ValueError("bad signature")
            padding = "=" * (-len(body) % 4)
            decoded = base64.urlsafe_b64decode(body + padding)
            payload = json.loads(decoded)
            if payload["e"] < time.time():
                raise ValueError("expired")
            return payload
        except (ValueError, KeyError, json.JSONDecodeError):
            raise Invalid("Yêu cầu tạo phòng họp không hợp lệ hoặc đã hết hạn. Hãy thử lại") from None

    async def _save_host_token(self, meeting_id: str, user_id: str, code: str) -> None:
        zak = await self._rooms.host_token(code)
        now = datetime.now(timezone.utc)
        await self._meeting_repository.set_zoom_token(meeting_id, zak, now, user_id)

    async def _create_room(self, meeting_id: str, user_id: str, code: str) -> None:
        now = datetime.now(timezone.utc)
        url = await self._rooms.create_room(code)
        await self._meeting_repository.set_meet_url(meeting_id, str(url))
        password = getattr(url, "password", None)
        if password:
            await self._meeting_repository.set_zoom_password(meeting_id, password)
        zak = getattr(url, "zak", None)
        if zak:
            await self._meeting_repository.set_zoom_token(meeting_id, zak, now, user_id)
