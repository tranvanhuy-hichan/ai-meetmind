from __future__ import annotations

from meetmind.modules.live.models.transcript import Segment


# Câu nói trả ra ngoài: không có cột search_text.
def segment_view(segment: Segment) -> dict:
    return {
        "id": segment.id,
        "meeting_id": segment.meeting_id,
        "speaker": segment.speaker,
        "start_ms": segment.start_ms,
        "end_ms": segment.end_ms,
        "text": segment.text,
        "lang": segment.lang,
        "participant_id": segment.participant_id,
        "is_final": segment.is_final,
        "source": segment.source,
        "spoken_at_ms": segment.spoken_at_ms,
    }
