from __future__ import annotations

from meetmind.common.errors import Invalid, PermissionDenied
from meetmind.common.ports import EventBus
from meetmind.common.topics import meeting_topic
from meetmind.modules.document.repositories.document import DocumentRepository
from meetmind.modules.meeting.services.access import Actor
from meetmind.modules.room.models.room import PresenterState
from meetmind.modules.meeting.repositories.meeting import MeetingRepository
from meetmind.modules.room.ports.room import PresenterStore
from meetmind.modules.room.services.presence import PresenceRegistry

MIN_ZOOM = 0.25
MAX_ZOOM = 5.0


class PresenterService:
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
        presenter = await self._store.get(meeting_id)
        if presenter is None:
            return None
        return {
            "user_id": presenter.user_id,
            "name": presenter.name,
            "position": presenter.position,
            "seq": presenter.seq,
        }

    async def claim(self, meeting_id: str, actor: Actor) -> None:
        current = await self._store.get(meeting_id)
        if current and current.user_id == actor.user_id:
            return
        wanted = PresenterState(actor.user_id, actor.name)
        may_take_over = actor.can_manage
        if not may_take_over:
            may_take_over = await self._is_abandoned(meeting_id, current)
        if may_take_over:
            await self._set(meeting_id, wanted)
            return
        is_taken = await self._store.put_if_absent(meeting_id, wanted)
        if is_taken:
            await self._announce(meeting_id, wanted)
            return
        request = {"type": "presenter.request", "user_id": actor.user_id, "name": actor.name}
        await self._publish(meeting_id, request)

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
        if not is_presenter and not actor.can_manage:
            raise PermissionDenied("Chỉ người đang trình bày hoặc chủ trì mới trao được quyền")
        target = await self._meeting_repository.get_participant(meeting_id, target_user_id)
        if target is None:
            raise Invalid("Người nhận quyền không thuộc phiên họp")
        new_presenter = PresenterState(target.user_id, target.name)
        await self._set(meeting_id, new_presenter)

    async def move(self, meeting_id: str, actor: Actor, position: dict) -> None:
        current = await self._store.get(meeting_id)
        if current is None or current.user_id != actor.user_id:
            raise PermissionDenied("Chỉ người đang trình bày mới điều khiển được vị trí")
        clamped = await self._clamp_position(meeting_id, position)
        seq = await self._store.move(meeting_id, actor.user_id, clamped)
        if seq is None:
            return    # somebody took over while the document was being looked up
        event = {"type": "presenter.position", "position": clamped, "seq": seq}
        await self._publish(meeting_id, event)

    async def clear(self, meeting_id: str) -> None:
        was_deleted = await self._store.delete(meeting_id)
        if was_deleted:
            event = {"type": "presenter.changed", "presenter": None}
            await self._publish(meeting_id, event)

    async def on_disconnect(self, meeting_id: str, user_id: str) -> None:
        current = await self._store.get(meeting_id)
        if current and current.user_id == user_id:
            await self.clear(meeting_id)

    async def _is_abandoned(self, meeting_id: str, current: PresenterState | None) -> bool:
        if current is None:
            return False
        is_online = await self._presence.has_user(meeting_id, current.user_id)
        return not is_online

    async def _set(self, meeting_id: str, state: PresenterState) -> None:
        await self._store.put(meeting_id, state)
        await self._announce(meeting_id, state)

    async def _announce(self, meeting_id: str, state: PresenterState) -> None:
        presenter = {"user_id": state.user_id, "name": state.name}
        event = {"type": "presenter.changed", "presenter": presenter}
        await self._publish(meeting_id, event)

    async def _publish(self, meeting_id: str, payload: dict) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, payload)

    async def _clamp_position(self, meeting_id: str, position: dict) -> dict:
        document_id = str(position.get("doc_id", ""))
        document = await self._document_repository.get_document(document_id)
        if document is None or document.meeting_id != meeting_id:
            raise Invalid("Tài liệu không tồn tại trong phiên họp")

        last_page = max(document.page_count, 1)
        page = int(position.get("page", 1))
        page = _clamp(page, 1, last_page)
        y_ratio = float(position.get("y_ratio", 0.0))
        y_ratio = _clamp(y_ratio, 0.0, 1.0)
        zoom = float(position.get("zoom", 1.0))
        zoom = _clamp(zoom, MIN_ZOOM, MAX_ZOOM)
        return {"doc_id": document.id, "page": page, "y_ratio": y_ratio, "zoom": zoom}


def _clamp(value: float, lowest: float, highest: float) -> float:
    value = max(value, lowest)
    return min(value, highest)
