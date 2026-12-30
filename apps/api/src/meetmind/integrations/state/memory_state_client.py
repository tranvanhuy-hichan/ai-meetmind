"""Shared state inside one process. Right for tests, the demo and a single API process."""
from __future__ import annotations

import time
from dataclasses import replace
from typing import Callable

from meetmind.modules.meeting.meeting_model import Connection, PresenterState, RaisedHand
from meetmind.modules.live.worker_model import Worker, WorkerKind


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


class MemoryHandStore:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._hands: dict[str, dict[str, RaisedHand]] = {}

    async def add(self, meeting_id: str, user_id: str, name: str) -> None:
        self._hands.setdefault(meeting_id, {}).setdefault(user_id, RaisedHand(user_id, name, self._clock()))

    async def remove(self, meeting_id: str, user_id: str) -> None:
        self._hands.get(meeting_id, {}).pop(user_id, None)

    async def clear(self, meeting_id: str) -> None:
        self._hands.pop(meeting_id, None)

    async def list(self, meeting_id: str) -> list[RaisedHand]:
        return sorted(self._hands.get(meeting_id, {}).values(), key=lambda hand: hand.raised_at)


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


class MemoryWorkerRegistry:
    def __init__(self, ttl_s: float = 30, clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl_s
        self._clock = clock
        self._expiry: dict[tuple[WorkerKind, Worker], float] = {}

    async def announce(self, kind: WorkerKind, worker: Worker) -> None:
        self._expiry[(kind, worker)] = self._clock() + self._ttl

    async def withdraw(self, kind: WorkerKind, worker: Worker) -> None:
        self._expiry.pop((kind, worker), None)

    async def alive(self, kind: WorkerKind) -> list[Worker]:
        now = self._clock()
        self._expiry = {key: expiry for key, expiry in self._expiry.items() if expiry > now}
        return sorted((worker for of_kind, worker in self._expiry if of_kind == kind), key=lambda worker: worker.address)
