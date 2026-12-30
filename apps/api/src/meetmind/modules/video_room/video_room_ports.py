from __future__ import annotations

from typing import Protocol


class MeetRooms(Protocol):
    def authorize_url(self, state: str) -> str: ...

    async def create_room(self, code: str) -> str:
        """Exchanges the authorization code and creates a room. Returns its meeting URL."""
        ...


class VideoRooms(Protocol):
    """Rooms on a media server that MeetMind runs its own meetings on."""

    url: str

    def issue_token(self, room: str, identity: str, name: str, audio_only: bool = False) -> str:
        """A short-lived pass that lets one person into one room."""
        ...

    async def close(self, room: str) -> None:
        """Disconnects everybody. Closing a room that is already gone is not an error."""
        ...
