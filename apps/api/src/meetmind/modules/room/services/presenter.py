from __future__ import annotations

from meetmind.common.errors import Invalid, PermissionDenied
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.document.repository import DocumentRepository
from meetmind.modules.meeting.services.access import Actor
from meetmind.modules.room.models.room import PresenterState
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.room.ports.room import PresenterStore
from meetmind.modules.room.services.presence import PresenceRegistry


class PresenterService:
    """One presenter per meeting. Everybody else can follow the presenter's reading position.

    Rules:
    - host/co-host can take over at any time;
    - a member can take over only if nobody is presenting, otherwise they send a request;
    - the presenter or a host/co-host can hand the role to any participant.
    Positions are page + fraction of the page, so they hold on any screen size.
    """

    def __init__(
        self,
        meeting_repository: MeetingRepository,
        document_repository: DocumentRepository,
        bus: EventBus,
        store: PresenterStore,
        presence: PresenceRegistry,
    ):
        self._meeting_repository = meeting_repository
        self._document_repository = document_repository
        self._bus = bus
        self._store = store
        self._presence = presence

    async def state(self, meeting_id: str) -> dict | None:
        st = await self._store.get(meeting_id)
        if st is None:
            return None
        return {"user_id": st.user_id, "name": st.name, "position": st.position, "seq": st.seq}

    async def claim(self, meeting_id: str, actor: Actor) -> None:
        current = await self._store.get(meeting_id)
        if current and current.user_id == actor.user_id:
            return
        wanted = PresenterState(actor.user_id, actor.name)
        if actor.can_manage or await self._is_abandoned(meeting_id, current):
            await self._set(meeting_id, wanted)
            return
        if await self._store.put_if_absent(meeting_id, wanted):
            await self._announce(meeting_id, wanted)
            return
        await self._publish(
            meeting_id,
            {"type": "presenter.request", "user_id": actor.user_id, "name": actor.name},
        )

    async def release(self, meeting_id: str, actor: Actor) -> None:
        current = await self._store.get(meeting_id)
        if current is None:
            return
        if current.user_id != actor.user_id and not actor.can_manage:
            raise PermissionDenied("Bạn không phải người đang trình bày")
        await self.clear(meeting_id)

    async def grant(self, meeting_id: str, actor: Actor, target_user_id: str) -> None:
        current = await self._store.get(meeting_id)
        is_presenter = current is not None and current.user_id == actor.user_id
        if not (is_presenter or actor.can_manage):
            raise PermissionDenied("Chỉ người đang trình bày hoặc chủ trì mới trao được quyền")
        target = await self._meeting_repository.get_participant(meeting_id, target_user_id)
        if target is None:
            raise Invalid("Người nhận quyền không thuộc phiên họp")
        await self._set(meeting_id, PresenterState(target.user_id, target.name))

    async def move(self, meeting_id: str, actor: Actor, position: dict) -> None:
        current = await self._store.get(meeting_id)
        if current is None or current.user_id != actor.user_id:
            raise PermissionDenied("Chỉ người đang trình bày mới điều khiển được vị trí")
        doc = await self._document_repository.get_document(str(position.get("doc_id", "")))
        if doc is None or doc.meeting_id != meeting_id:
            raise Invalid("Tài liệu không tồn tại trong phiên họp")
        page = min(max(int(position.get("page", 1)), 1), max(doc.page_count, 1))
        y_ratio = min(max(float(position.get("y_ratio", 0.0)), 0.0), 1.0)
        zoom = min(max(float(position.get("zoom", 1.0)), 0.25), 5.0)
        clamped = {"doc_id": doc.id, "page": page, "y_ratio": y_ratio, "zoom": zoom}
        seq = await self._store.move(meeting_id, actor.user_id, clamped)
        if seq is None:
            return  # somebody took over while the document was being looked up
        await self._publish(meeting_id, {"type": "presenter.position", "position": clamped, "seq": seq})

    async def clear(self, meeting_id: str) -> None:
        if await self._store.delete(meeting_id):
            await self._publish(meeting_id, {"type": "presenter.changed", "presenter": None})

    async def on_disconnect(self, meeting_id: str, user_id: str) -> None:
        current = await self._store.get(meeting_id)
        if current and current.user_id == user_id:
            await self.clear(meeting_id)

    async def _set(self, meeting_id: str, state: PresenterState) -> None:
        await self._store.put(meeting_id, state)
        await self._announce(meeting_id, state)

    async def _is_abandoned(self, meeting_id: str, current: PresenterState | None) -> bool:
        """The API process of the presenter died before it could take the role back."""
        return current is not None and not await self._presence.has_user(meeting_id, current.user_id)

    async def _announce(self, meeting_id: str, state: PresenterState) -> None:
        await self._publish(
            meeting_id,
            {"type": "presenter.changed", "presenter": {"user_id": state.user_id, "name": state.name}},
        )

    async def _publish(self, meeting_id: str, payload: dict) -> None:
        await self._bus.publish(meeting_topic(meeting_id), payload)
