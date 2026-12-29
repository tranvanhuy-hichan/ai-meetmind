"""Shared state inside one process. Right for tests, the demo and a single API process."""
from __future__ import annotations

from dataclasses import replace

from meetmind.domain.models import Connection, PresenterState


class MemoryPresenceStore:
    def __init__(self) -> None:
        self._connections: dict[str, Connection] = {}

    async def save(self, conn: Connection) -> None:
        self._connections[conn.conn_id] = replace(conn)

    async def remove(self, conn: Connection) -> None:
        self._connections.pop(conn.conn_id, None)

    async def connections(self, meeting_id: str) -> list[Connection]:
        return [c for c in self._connections.values() if c.meeting_id == meeting_id]


class MemoryPresenterStore:
    def __init__(self) -> None:
        self._states: dict[str, PresenterState] = {}

    async def get(self, meeting_id: str) -> PresenterState | None:
        return self._states.get(meeting_id)

    async def put(self, meeting_id: str, state: PresenterState) -> None:
        self._states[meeting_id] = state

    async def put_if_absent(self, meeting_id: str, state: PresenterState) -> bool:
        if meeting_id in self._states:
            return False
        self._states[meeting_id] = state
        return True

    async def move(self, meeting_id: str, user_id: str, position: dict) -> int | None:
        state = self._states.get(meeting_id)
        if state is None or state.user_id != user_id:
            return None
        state.seq += 1
        state.position = position
        return state.seq

    async def delete(self, meeting_id: str) -> bool:
        return self._states.pop(meeting_id, None) is not None


class MemoryMeetingLeases:
    def __init__(self) -> None:
        self._held: set[str] = set()

    async def acquire(self, meeting_id: str) -> bool:
        if meeting_id in self._held:
            return False
        self._held.add(meeting_id)
        return True

    async def renew(self, meeting_id: str) -> bool:
        return meeting_id in self._held

    async def release(self, meeting_id: str) -> None:
        self._held.discard(meeting_id)

    async def is_held(self, meeting_id: str) -> bool:
        return meeting_id in self._held
