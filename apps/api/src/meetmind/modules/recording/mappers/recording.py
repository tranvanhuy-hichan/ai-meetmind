from __future__ import annotations

from meetmind.modules.recording.models.recording import Recording


def recording_view(recording: Recording) -> dict:
    return {
        "id": recording.id,
        "status": recording.status,
        "started_at": recording.started_at,
        "duration_ms": recording.duration_ms,
        "size": recording.size,
    }
