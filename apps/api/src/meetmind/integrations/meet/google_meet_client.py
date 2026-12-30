from __future__ import annotations

from urllib.parse import urlencode

import httpx

from meetmind.common.errors import Invalid

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SPACES_URL = "https://meet.googleapis.com/v2/spaces"
SCOPE = "https://www.googleapis.com/auth/meetings.space.created"    # only spaces this app creates


class GoogleMeetRooms:
    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        access_type: str = "OPEN",
        client: httpx.AsyncClient | None = None,
    ):
        if client is None:
            client = httpx.AsyncClient(timeout=30)
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._access_type = access_type
        self._http = client

    def authorize_url(self, state: str) -> str:
        query = urlencode(
            {
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "response_type": "code",
                "scope": SCOPE,
                "access_type": "online",
                "include_granted_scopes": "true",
                "state": state,
            }
        )
        return AUTH_URL + "?" + query

    async def create_room(self, code: str) -> str:
        access_token = await self._exchange_code(code)

        response = await self._http.post(
            SPACES_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"config": {"accessType": self._access_type}},
        )
        if response.status_code == 403:
            raise Invalid(
                "Google không cho tạo phòng. Kiểm tra đã bật Google Meet REST API cho project này, đã thêm scope "
                f"meetings.space.created và email của bạn là người dùng thử nghiệm. Chi tiết: {_reason(response)}"
            )
        if response.status_code != 200:
            raise Invalid(f"Không tạo được phòng Meet: {_reason(response)}")

        meeting_uri = response.json().get("meetingUri")
        if not meeting_uri:
            raise Invalid("Google không trả về link phòng Meet")
        return str(meeting_uri)

    async def _exchange_code(self, code: str) -> str:
        response = await self._http.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "redirect_uri": self._redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if response.status_code != 200:
            raise Invalid(f"Google từ chối mã xác nhận: {_reason(response)}")
        return response.json()["access_token"]


def _reason(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300]
    if not isinstance(body, dict):
        return str(body)[:300]

    error = body.get("error")
    if isinstance(error, dict):
        message = error.get("message") or error
        return str(message)[:300]
    if body.get("error_description"):
        return str(body["error_description"])[:300]
    return str(error or body)[:300]
