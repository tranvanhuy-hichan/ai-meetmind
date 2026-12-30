from __future__ import annotations

from meetmind.modules.room.ports.room import PresenceStore
from meetmind.modules.room.models.room import Connection


class PresenceRegistry:
    def __init__(self, store: PresenceStore) -> None:
        self._store = store

    async def save(self, connection: Connection) -> None:
        await self._store.save(connection)

    async def leave(self, connection: Connection) -> None:
        await self._store.remove(connection)

    async def languages(self, meeting_id: str) -> set[str]:
        connections = await self._store.connections(meeting_id)
        return {connection.lang for connection in connections if connection.lang}

    async def online(self, meeting_id: str) -> list[dict]:
        connections = await self._store.connections(meeting_id)
        names: dict[str, str] = {}
        for connection in connections:
            if connection.user_id not in names:
                names[connection.user_id] = connection.name
        return [{"user_id": user_id, "name": name} for user_id, name in names.items()]

    async def has_user(self, meeting_id: str, user_id: str) -> bool:
        connections = await self._store.connections(meeting_id)
        return any(connection.user_id == user_id for connection in connections)
