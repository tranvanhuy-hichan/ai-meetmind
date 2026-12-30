import uuid

from meetmind.modules.live.models.transcript import Segment


class FasterWhisperASR:
    def __init__(self, model: str = 'small', device: str = 'auto', compute_type: str = 'int8'):
        from meetmind_speech.engine import FasterWhisperEngine

        self._engine = FasterWhisperEngine(model, device, compute_type)

    async def transcribe_file(self, path: str, lang: str | None = None) -> list[Segment]:
        results = await self._engine.transcribe_file(path, lang)

        segments = []
        for result in results:
            segment = Segment(
                id='seg_' + uuid.uuid4().hex[:10],
                meeting_id='',
                speaker='Người nói',
                start_ms=result.start_ms,
                end_ms=result.end_ms,
                text=result.text,
                lang=result.lang,
                source='whisper',
            )
            segments.append(segment)
        return segments
