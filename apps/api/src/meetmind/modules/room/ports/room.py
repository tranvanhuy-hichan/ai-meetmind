from __future__ import annotations

from typing import Protocol

from meetmind.modules.room.models.room import Connection, PresenterState, RaisedHand


class PresenceStore(Protocol):
    async def save(self, conn: Connection) -> None: ...

    async def remove(self, conn: Connection) -> None: ...

    async def connections(self, meeting_id: str) -> list[Connection]: ...


class PresenterStore(Protocol):
    async def get(self, meeting_id: str) -> PresenterState | None: ...

    async def put(self, meeting_id: str, state: PresenterState) -> None: ...

    async def put_if_absent(self, meeting_id: str, state: PresenterState) -> bool:
        ...

    async def move(self, meeting_id: str, user_id: str, position: dict) -> int | None:
        ...

    async def delete(self, meeting_id: str) -> bool:
        ...


class HandStore(Protocol):
    async def add(self, meeting_id: str, user_id: str, name: str) -> None:
        ...

    async def remove(self, meeting_id: str, user_id: str) -> None: ...

    async def clear(self, meeting_id: str) -> None: ...

    async def list(self, meeting_id: str) -> list[RaisedHand]:
        ...
