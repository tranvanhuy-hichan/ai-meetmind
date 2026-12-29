from __future__ import annotations

from datetime import timedelta

from livekit import api

BOT_IDENTITY = "meetmind-bot"


class LiveKitRooms:
    """Rooms on a LiveKit server or LiveKit Cloud. LiveKit creates a room when the first person enters it."""

    def __init__(self, url: str, api_key: str, api_secret: str, token_ttl_s: int = 600):
        self.url = url
        self._key = api_key
        self._secret = api_secret
        self._token_ttl = timedelta(seconds=token_ttl_s)

    def issue_token(self, room: str, identity: str, name: str, audio_only: bool = False) -> str:
        grants = api.VideoGrants(
            room_join=True, room=room, can_publish=True, can_subscribe=True, can_publish_data=False
        )
        if audio_only:
            grants.can_publish_sources = ["microphone", "screen_share", "screen_share_audio"]
        return self._sign(identity, name, grants)

    def issue_bot_token(self, room: str) -> str:
        """The bot only listens. It is hidden so it takes no tile; the page itself says that speech is recorded."""
        grants = api.VideoGrants(
            room_join=True, room=room, can_publish=False, can_subscribe=True, can_publish_data=False, hidden=True
        )
        return self._sign(BOT_IDENTITY, "MeetMind", grants)

    async def close(self, room: str) -> None:
        async with api.LiveKitAPI(self.url, self._key, self._secret) as client:
            try:
                await client.room.delete_room(api.DeleteRoomRequest(room=room))
            except api.TwirpError as exc:
                if exc.code != api.TwirpErrorCode.NOT_FOUND:
                    raise

    def _sign(self, identity: str, name: str, grants: api.VideoGrants) -> str:
        token = api.AccessToken(self._key, self._secret)
        token = token.with_identity(identity).with_name(name).with_grants(grants).with_ttl(self._token_ttl)
        return token.to_jwt()
