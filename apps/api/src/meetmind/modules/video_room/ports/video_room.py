from __future__ import annotations

from typing import Protocol


class MeetRooms(Protocol):
    def authorize_url(self, state: str) -> str: ...

    async def create_room(self, code: str) -> str:
        ...


class VideoRooms(Protocol):
    url: str

    def issue_token(self, room: str, identity: str, name: str, audio_only: bool = False) -> str:
        ...

    async def close(self, room: str) -> None:
        ...
