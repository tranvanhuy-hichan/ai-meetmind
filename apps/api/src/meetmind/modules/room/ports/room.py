from __future__ import annotations

from typing import Protocol

from meetmind.modules.room.models.room import Connection, PresenterState, RaisedHand


class PresenceStore(Protocol):
    """Open connections per meeting. A connection that is not saved again in time counts as gone."""

    async def save(self, conn: Connection) -> None: ...

    async def remove(self, conn: Connection) -> None: ...

    async def connections(self, meeting_id: str) -> list[Connection]: ...


class PresenterStore(Protocol):
    async def get(self, meeting_id: str) -> PresenterState | None: ...

    async def put(self, meeting_id: str, state: PresenterState) -> None: ...

    async def put_if_absent(self, meeting_id: str, state: PresenterState) -> bool:
        """False when somebody else became the presenter first."""
        ...

    async def move(self, meeting_id: str, user_id: str, position: dict) -> int | None:
        """Stores the position and returns its sequence number; None when `user_id` is no longer the presenter."""
        ...

    async def delete(self, meeting_id: str) -> bool:
        """True when there was a presenter to remove."""
        ...


class HandStore(Protocol):
    async def add(self, meeting_id: str, user_id: str, name: str) -> None:
        """A hand that is up already keeps its place."""
        ...

    async def remove(self, meeting_id: str, user_id: str) -> None: ...

    async def clear(self, meeting_id: str) -> None: ...

    async def list(self, meeting_id: str) -> list[RaisedHand]:
        """First raised first."""
        ...
