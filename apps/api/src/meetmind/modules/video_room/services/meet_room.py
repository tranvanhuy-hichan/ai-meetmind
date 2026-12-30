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
    """Creates a Google Meet room for a meeting and stores its link.

    The state value that travels through Google's consent screen is signed and short-lived, so the callback
    cannot be forged and cannot be replayed later or for another meeting."""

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
        """Returns the platform URL the browser must open. Only a host or co-host may do this.
        `host_only` (Zoom): keep the existing room and only refresh the host's Zoom token."""
        await self._access.manager(meeting_id, user_id)
        payload = {"m": meeting_id, "u": user_id, "e": int(time.time()) + self._ttl}
        if host_only:
            payload["h"] = 1
        return self._rooms.authorize_url(self._sign(payload))

    async def complete(self, state: str, code: str) -> str:
        """Called when Google sends the browser back. Returns the meeting id that now has a link."""
        payload = self._verify(state)
        meeting_id = payload["m"]
        await self._access.manager(meeting_id, payload["u"])  # still allowed to manage it
        now = datetime.now(timezone.utc)
        if payload.get("h"):
            zak = await self._rooms.host_token(code)
            await self._meeting_repository.update_meeting(meeting_id, zoom_zak=zak, zoom_zak_at=now, zoom_host_id=payload["u"])
            return meeting_id
        url = await self._rooms.create_room(code)
        fields = {"meet_url": str(url)}
        if getattr(url, "password", None):
            fields["zoom_password"] = url.password
        if getattr(url, "zak", None):
            fields.update(zoom_zak=url.zak, zoom_zak_at=now, zoom_host_id=payload["u"])
        await self._meeting_repository.update_meeting(meeting_id, **fields)
        return meeting_id

    def _sign(self, payload: dict) -> str:
        body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
        mac = hmac.new(self._secret, body.encode(), hashlib.sha256).hexdigest()
        return f"{body}.{mac}"

    def _verify(self, state: str) -> dict:
        try:
            body, mac = state.rsplit(".", 1)
            expected = hmac.new(self._secret, body.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(mac, expected):
                raise ValueError("bad signature")
            payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
            if payload["e"] < time.time():
                raise ValueError("expired")
            return payload
        except (ValueError, KeyError, json.JSONDecodeError):
            raise Invalid("Yêu cầu tạo phòng họp không hợp lệ hoặc đã hết hạn. Hãy thử lại") from None
