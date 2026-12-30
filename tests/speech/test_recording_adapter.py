from meetmind.integrations.speech.faster_whisper_client import FasterWhisperASR
from meetmind_speech.engine import FasterWhisperEngine
from meetmind_speech.models import RecognitionSpan


async def test_engine_spans_are_adapted_to_domain_segments(monkeypatch):
    async def recognize(self, path, lang):
        assert path == 'meeting.wav' and lang == 'vi'
        return [RecognitionSpan(start_ms=150, end_ms=1200, text='Xin chào', lang='vi')]
    monkeypatch.setattr(FasterWhisperEngine, 'transcribe_file', recognize)
    first = (await FasterWhisperASR().transcribe_file('meeting.wav', 'vi'))[0]
    second = (await FasterWhisperASR().transcribe_file('meeting.wav', 'vi'))[0]
    assert first.id != second.id
    assert first.meeting_id == '' and first.speaker == 'Người nói'
    assert (first.start_ms, first.end_ms, first.text, first.lang, first.source) == (150,1200,'Xin chào','vi','whisper')
