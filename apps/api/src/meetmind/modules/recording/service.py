"""Recording a meeting: the host starts and stops it, everyone in the meeting can listen afterwards.

The bot writes the raw sound to a file in `folder` named after the recording; here it is encoded and stored."""
from __future__ import annotations

import logging
from pathlib import Path

from meetmind.common.checks import require_found
from meetmind.common.errors import Invalid, NotFound
from meetmind.common.ports import EventBus, ObjectStore
from meetmind.common.topics import meeting_topic
from meetmind.modules.live.services.pipeline import LivePipeline
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.meeting.models.meeting import MeetingStatus
from meetmind.modules.meeting.ports.meeting import MeetingLeases
from meetmind.modules.recording.model import Recording, RecordingStatus
from meetmind.modules.recording.ports import AudioEncoder
from meetmind.modules.recording.repository import RecordingRepository

log = logging.getLogger(__name__)

_MIN_MS = 1000  # pressed by mistake
_PCM_BYTES_PER_MS = 32


def recording_key(recording: Recording) -> str:
    return f"meetings/{recording.meeting_id}/recordings/{recording.id}.m4a"


class RecordingArchive:
    """Keeps finished recordings and hands them out."""

    def __init__(
        self,
        recordings: RecordingRepository,
        access: AccessService,
        store: ObjectStore,
        encoder: AudioEncoder,
        bus: EventBus,
    ):
        self._recordings = recordings
        self._access = access
        self._store = store
        self._encoder = encoder
        self._bus = bus

    async def save(self, path: str) -> None:
        """The raw file stays on disk when this fails, and is tried again at the next start."""
        pcm = Path(path)
        recording = await self._recordings.get(pcm.stem)
        if recording is None:
            pcm.unlink(missing_ok=True)
            return
        try:
            duration_ms = pcm.stat().st_size // _PCM_BYTES_PER_MS
            if duration_ms < _MIN_MS:
                await self._recordings.delete(recording.id)
                pcm.unlink()
                return
            await self._update(recording, status=RecordingStatus.SAVING, duration_ms=duration_ms)
            data = await self._encoder.encode(pcm)
            await self._store.put(recording_key(recording), data)
            await self._update(recording, status=RecordingStatus.READY, size=len(data))
            pcm.unlink()
        except Exception:
            log.exception("could not save the recording %s", recording.id)
            await self._update(recording, status=RecordingStatus.FAILED)
        finally:
            await self._changed(recording.meeting_id)

    async def resume(self, folder: Path, leases: MeetingLeases) -> None:
        """Saves what a previous run of this process left behind."""
        for pcm in sorted(folder.glob("*.pcm")):
            recording = await self._recordings.get(pcm.stem)
            if recording is None or not await leases.is_held(recording.meeting_id):
                await self.save(str(pcm))

    async def list_for(self, meeting_id: str, user_id: str) -> list[Recording]:
        await self._access.member(meeting_id, user_id)
        return await self._recordings.list_for(meeting_id)

    async def read(self, recording_id: str, user_id: str) -> tuple[Recording, bytes]:
        recording = await self._get(recording_id)
        await self._access.member(recording.meeting_id, user_id)
        if recording.status != RecordingStatus.READY:
            raise NotFound("Bản ghi chưa sẵn sàng")
        return recording, await self._store.get(recording_key(recording))

    async def delete(self, recording_id: str, user_id: str) -> None:
        recording = await self._get(recording_id)
        await self._access.manager(recording.meeting_id, user_id)
        if recording.status in (RecordingStatus.RECORDING, RecordingStatus.SAVING):
            if (await self._access.meeting(recording.meeting_id)).status == MeetingStatus.LIVE:
                raise Invalid("Hãy dừng ghi âm trước khi xóa")
        await self._store.delete(recording_key(recording))
        await self._recordings.delete(recording.id)
        await self._changed(recording.meeting_id)

    async def _get(self, recording_id: str) -> Recording:
        recording = require_found(await self._recordings.get(recording_id), "Không tìm thấy bản ghi")
        return recording

    async def _update(self, recording: Recording, **fields: object) -> None:
        await self._recordings.update(recording.id, **fields)
        await self._changed(recording.meeting_id)

    async def _changed(self, meeting_id: str) -> None:
        await self._bus.publish(meeting_topic(meeting_id), {"type": "recordings.changed"})


class RecordingControl:
    """The record button."""

    def __init__(self, recordings: RecordingRepository, access: AccessService, pipeline: LivePipeline, bus: EventBus):
        self._recordings = recordings
        self._access = access
        self._pipeline = pipeline
        self._bus = bus

    async def start(self, meeting_id: str, user_id: str) -> Recording:
        await self._access.manager(meeting_id, user_id)
        meeting = await self._access.meeting(meeting_id)
        if meeting.platform != "livekit":
            raise Invalid("Hiện chỉ ghi âm được cuộc họp trong phòng LiveKit")
        if meeting.status != MeetingStatus.LIVE:
            raise Invalid("Chỉ ghi âm được khi cuộc họp đang diễn ra")
        if await self._active(meeting_id):
            raise Invalid("Cuộc họp đang được ghi âm")
        recording = await self._recordings.add(meeting_id)
        try:
            await self._pipeline.start_recording(meeting_id, recording.id)
        except Exception:
            await self._recordings.delete(recording.id)
            raise
        await self._bus.publish(meeting_topic(meeting_id), {"type": "recordings.changed"})
        return recording

    async def stop(self, meeting_id: str, user_id: str) -> None:
        await self._access.manager(meeting_id, user_id)
        if not await self._active(meeting_id):
            raise Invalid("Cuộc họp chưa được ghi âm")
        await self._pipeline.stop_recording(meeting_id)

    async def _active(self, meeting_id: str) -> bool:
        return any(r.status == RecordingStatus.RECORDING for r in await self._recordings.list_for(meeting_id))
