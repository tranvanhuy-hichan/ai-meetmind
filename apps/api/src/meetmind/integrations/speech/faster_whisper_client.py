"""Optional local recording ASR: translate engine output into domain segments."""
import uuid

from meetmind.modules.live.models.transcript import Segment


class FasterWhisperASR:
    def __init__(self, model: str = 'small', device: str = 'auto', compute_type: str = 'int8'):
        from meetmind_speech.engine import FasterWhisperEngine

        self._engine = FasterWhisperEngine(model, device, compute_type)

    async def transcribe_file(self, path: str, lang: str | None = None) -> list[Segment]:
        return [Segment(id='seg_' + uuid.uuid4().hex[:10], meeting_id='', speaker='Người nói',
                        start_ms=s.start_ms, end_ms=s.end_ms, text=s.text, lang=s.lang, source='whisper')
                for s in await self._engine.transcribe_file(path, lang)]
