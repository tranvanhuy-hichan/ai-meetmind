from __future__ import annotations

import logging
from pathlib import Path

from meetmind.common.errors import Invalid, NotFound
from meetmind.common.ports import EventBus, ObjectStore
from meetmind.common.topics import meeting_topic
from meetmind.modules.live.services.pipeline import LivePipeline
from meetmind.modules.meeting.services.access import AccessService
from meetmind.modules.meeting.models.meeting import MeetingStatus
from meetmind.modules.meeting.ports.meeting import MeetingLeases
from meetmind.modules.recording.models.recording import Recording, RecordingStatus
from meetmind.modules.recording.ports.recording import AudioEncoder
from meetmind.modules.recording.repositories.recording import RecordingRepository

log = logging.getLogger(__name__)

_MIN_MS = 1000    # pressed by mistake
_PCM_BYTES_PER_MS = 32


class RecordingArchive:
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
        pcm_path = Path(path)
        recording = await self._recordings.get(pcm_path.stem)
        if recording is None:
            pcm_path.unlink(missing_ok=True)
            return

        try:
            await self._upload(recording, pcm_path)
        except Exception:
            log.exception("could not save the recording %s", recording.id)
            await self._recordings.mark_failed(recording.id)
            await self._changed(recording.meeting_id)
        finally:
            await self._changed(recording.meeting_id)

    async def resume(self, folder: Path, leases: MeetingLeases) -> None:
        pcm_paths = sorted(folder.glob("*.pcm"))
        for pcm_path in pcm_paths:
            recording = await self._recordings.get(pcm_path.stem)
            if recording is not None:
                is_still_recording = await leases.is_held(recording.meeting_id)
                if is_still_recording:
                    continue
            await self.save(str(pcm_path))

    async def list_for(self, meeting_id: str, user_id: str) -> list[Recording]:
        await self._access.require_member(meeting_id, user_id)
        return await self._recordings.list_for(meeting_id)

    async def read(self, recording_id: str, user_id: str) -> tuple[Recording, bytes]:
        recording = await self._find_recording(recording_id)
        await self._access.require_member(recording.meeting_id, user_id)
        if recording.status != RecordingStatus.READY:
            raise NotFound("Bản ghi chưa sẵn sàng")

        key = recording_key(recording)
        data = await self._store.get(key)
        return recording, data

    async def delete(self, recording_id: str, user_id: str) -> None:
        recording = await self._find_recording(recording_id)
        await self._access.require_manager(recording.meeting_id, user_id)
        await self._check_not_recording(recording)

        key = recording_key(recording)
        await self._store.delete(key)
        await self._recordings.delete(recording.id)
        await self._changed(recording.meeting_id)

    async def _upload(self, recording: Recording, pcm_path: Path) -> None:
        file_size = pcm_path.stat().st_size
        duration_ms = file_size // _PCM_BYTES_PER_MS
        if duration_ms < _MIN_MS:
            await self._recordings.delete(recording.id)
            pcm_path.unlink()
            return
        await self._recordings.mark_saving(recording.id, duration_ms)
        await self._changed(recording.meeting_id)

        data = await self._encoder.encode(pcm_path)
        key = recording_key(recording)
        await self._store.put(key, data)
        await self._recordings.mark_ready(recording.id, len(data))
        await self._changed(recording.meeting_id)
        pcm_path.unlink()

    async def _changed(self, meeting_id: str) -> None:
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, {"type": "recordings.changed"})

    async def _find_recording(self, recording_id: str) -> Recording:
        recording = await self._recordings.get(recording_id)
        if recording is None:
            raise NotFound("Không tìm thấy bản ghi")
        return recording

    async def _check_not_recording(self, recording: Recording) -> None:
        if recording.status not in (RecordingStatus.RECORDING, RecordingStatus.SAVING):
            return
        meeting = await self._access.get_meeting(recording.meeting_id)
        if meeting.status == MeetingStatus.LIVE:
            raise Invalid("Hãy dừng ghi âm trước khi xóa")


class RecordingControl:
    def __init__(self, recordings: RecordingRepository, access: AccessService, pipeline: LivePipeline, bus: EventBus):
        self._recordings = recordings
        self._access = access
        self._pipeline = pipeline
        self._bus = bus

    async def start(self, meeting_id: str, user_id: str) -> Recording:
        await self._access.require_manager(meeting_id, user_id)
        meeting = await self._access.get_meeting(meeting_id)
        if meeting.platform != "livekit":
            raise Invalid("Hiện chỉ ghi âm được cuộc họp trong phòng LiveKit")
        if meeting.status != MeetingStatus.LIVE:
            raise Invalid("Chỉ ghi âm được khi cuộc họp đang diễn ra")
        if await self._is_recording(meeting_id):
            raise Invalid("Cuộc họp đang được ghi âm")

        recording = await self._recordings.add(meeting_id)
        try:
            await self._pipeline.start_recording(meeting_id, recording.id)
        except Exception:
            await self._recordings.delete(recording.id)
            raise
        topic = meeting_topic(meeting_id)
        await self._bus.publish(topic, {"type": "recordings.changed"})
        return recording

    async def stop(self, meeting_id: str, user_id: str) -> None:
        await self._access.require_manager(meeting_id, user_id)
        if not await self._is_recording(meeting_id):
            raise Invalid("Cuộc họp chưa được ghi âm")
        await self._pipeline.stop_recording(meeting_id)

    async def _is_recording(self, meeting_id: str) -> bool:
        recordings = await self._recordings.list_for(meeting_id)
        for recording in recordings:
            if recording.status == RecordingStatus.RECORDING:
                return True
        return False


def recording_key(recording: Recording) -> str:
    return f"meetings/{recording.meeting_id}/recordings/{recording.id}.m4a"
