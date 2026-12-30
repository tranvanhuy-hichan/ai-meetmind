from __future__ import annotations

import time
from urllib.parse import urlencode

import httpx
import jwt

from meetmind.common.errors import Invalid
from meetmind.modules.meeting.models.platform import MeetingLink

AUTH_URL = "https://zoom.us/oauth/authorize"
TOKEN_URL = "https://zoom.us/oauth/token"
MEETINGS_URL = "https://api.zoom.us/v2/users/me/meetings"
TOKEN_API_URL = "https://api.zoom.us/v2/users/me/token"    # ?type=zak: a token that lives about two hours


def sdk_signature(sdk_key: str, sdk_secret: str, meeting_number: str, role: int = 0, ttl_s: int = 2 * 3600) -> str:
    now = int(time.time())
    expires_at = now + ttl_s
    claims = {
        "appKey": sdk_key,
        "sdkKey": sdk_key,
        "mn": meeting_number,
        "role": role,
        "iat": now,
        "exp": expires_at,
        "tokenExp": expires_at,
    }
    return jwt.encode(claims, sdk_secret, algorithm="HS256")


class ZoomMeetRooms:
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, client: httpx.AsyncClient | None = None):
        if client is None:
            client = httpx.AsyncClient(timeout=30)
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._http = client

    def authorize_url(self, state: str) -> str:
        query = urlencode(
            {"response_type": "code", "client_id": self._client_id, "redirect_uri": self._redirect_uri, "state": state}
        )
        return AUTH_URL + "?" + query

    async def host_token(self, code: str) -> str:
        access_token = await self._access_token(code)
        return await self._zak(access_token)

    async def create_room(self, code: str) -> MeetingLink:
        access_token = await self._access_token(code)
        room = await self._create_meeting(access_token)

        join_url = room.get("join_url")
        if not join_url:
            raise Invalid("Zoom không trả về link cuộc họp")
        try:
            zak = await self._zak(access_token)
        except Invalid:
            zak = None         # the room still works; the user is asked for host access again later

        password = room.get("password") or None
        return MeetingLink(str(join_url), password, zak)

    async def _access_token(self, code: str) -> str:
        response = await self._http.post(
            TOKEN_URL,
            auth=(self._client_id, self._client_secret),
            data={"grant_type": "authorization_code", "code": code, "redirect_uri": self._redirect_uri},
        )
        if response.status_code != 200:
            raise Invalid(f"Zoom từ chối mã xác nhận: {_reason(response)}")
        return response.json()["access_token"]

    async def _create_meeting(self, access_token: str) -> dict:
        response = await self._http.post(
            MEETINGS_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "topic": "MeetMind",
                "type": 3,     # recurring, no fixed time: the room stays valid until the host ends it, like a Meet room
                "settings": {
                    "join_before_host": True,  # nobody has to be there first for the bot to get in
                    "waiting_room": False,
                    "approval_type": 2,
                    "meeting_authentication": False,
                },
            },
        )
        if response.status_code in (400, 401, 403):
            raise Invalid(
                "Zoom không cho tạo cuộc họp. Kiểm tra app Zoom đã có scope meeting:write:meeting và redirect URL "
                f"khớp với cấu hình. Chi tiết: {_reason(response)}"
            )
        if response.status_code not in (200, 201):
            raise Invalid(f"Không tạo được cuộc họp Zoom: {_reason(response)}")
        return response.json()

    async def _zak(self, access_token: str) -> str:
        response = await self._http.get(
            TOKEN_API_URL, params={"type": "zak"}, headers={"Authorization": f"Bearer {access_token}"}
        )
        if response.status_code != 200 or not response.json().get("token"):
            raise Invalid(
                "Zoom không cấp token host. Thêm scope user:read:token cho app Zoom (Scopes), lưu lại rồi cấp quyền lại. "
                f"Chi tiết: {_reason(response)}"
            )
        return str(response.json()["token"])


def _reason(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(body, dict):
        message = body.get("message") or body.get("reason") or body.get("error") or body
        return str(message)[:300]
    return str(body)[:300]
