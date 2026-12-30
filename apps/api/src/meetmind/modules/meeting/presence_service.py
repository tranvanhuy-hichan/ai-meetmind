from __future__ import annotations

from meetmind.modules.meeting.meeting_ports import PresenceStore
from meetmind.modules.meeting.meeting_model import Connection


class PresenceRegistry:
    """Who is connected to a meeting right now, and which language each person reads."""

    def __init__(self, store: PresenceStore) -> None:
        self._store = store

    async def save(self, conn: Connection) -> None:
        """Call on joining, after a change, and regularly while the connection is open."""
        await self._store.save(conn)

    async def leave(self, conn: Connection) -> None:
        await self._store.remove(conn)

    async def languages(self, meeting_id: str) -> set[str]:
        connections = await self._store.connections(meeting_id)
        return {c.lang for c in connections if c.lang}

    async def online(self, meeting_id: str) -> list[dict]:
        names: dict[str, str] = {}
        for conn in await self._store.connections(meeting_id):
            names.setdefault(conn.user_id, conn.name)
        return [{"user_id": user_id, "name": name} for user_id, name in names.items()]

    async def has_user(self, meeting_id: str, user_id: str) -> bool:
        connections = await self._store.connections(meeting_id)
        return any(c.user_id == user_id for c in connections)
