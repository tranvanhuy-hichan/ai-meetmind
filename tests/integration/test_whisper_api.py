from __future__ import annotations

import ast
import asyncio
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from starlette.testclient import TestClient

from meetmind.integrations.bot.attendee_bot_client import AttendeeBot
from meetmind.app.adapters import build_bot
from meetmind_transcription.app import WhisperSettings, create_app
from meetmind.modules.live.models.transcript import Segment


class StubASR:
    def __init__(self):
        self.loaded = False
        self.calls = []

    def load(self):
        self.loaded = True

    async def transcribe_file(self, path, lang=None):
        self.calls.append((Path(path).read_bytes(), lang, path))
        return [Segment(id='s1', meeting_id='', speaker='Người nói', start_ms=0,
                        end_ms=900, text='Xin chào mọi người.', lang='vi', source='whisper')]


def test_local_api_authenticates_audio_and_returns_attendee_compatible_json():
    asr = StubASR()
    app = create_app(WhisperSettings(_env_file=None, api_key='local-secret', max_upload_mb=1), asr=asr)
    with TestClient(app) as client:
        assert asr.loaded
        assert client.get('/health').json()['engine'] == 'faster-whisper'
        payload = {'files': {'file': ('clip.mp3', b'audio from Attendee', 'audio/mpeg')},
                   'data': {'model': 'local-whisper', 'language': 'vi'}}
        assert client.post('/v1/audio/transcriptions', **payload).status_code == 401
        auth = {'Authorization': 'Bearer local-secret'}
        result = client.post('/v1/audio/transcriptions', headers=auth, **payload)
        assert result.status_code == 200
        assert result.json() == {'text': 'Xin chào mọi người.', 'language': 'vi'}
        assert asr.calls[0][:2] == (b'audio from Attendee', 'vi')
        assert not Path(asr.calls[0][2]).exists()
        for content, status in [(b'', 400), (b'x' * (1024 * 1024 + 1), 413)]:
            response = client.post('/v1/audio/transcriptions', headers=auth,
                                   data={'model': 'local-whisper'}, files={'file': ('audio', content)})
            assert response.status_code == status
        assert client.post('/v1/audio/transcriptions', headers=auth,
                           data={'model': 'remote-model'}, files={'file': ('audio', b'x')}).status_code == 400
    assert len(asr.calls) == 1


def test_service_requires_a_local_token():
    with pytest.raises(ValueError, match='WHISPER_API_KEY'):
        create_app(WhisperSettings(_env_file=None, api_key=''))


async def test_service_bounds_pending_work_without_losing_the_active_request():
    entered, release = asyncio.Event(), asyncio.Event()

    class SlowASR(StubASR):
        async def transcribe_file(self, path, lang=None):
            entered.set()
            await release.wait()
            return await super().transcribe_file(path, lang)

    app = create_app(WhisperSettings(_env_file=None, api_key='local-secret', max_pending=1), asr=SlowASR())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://whisper',
                                 headers={'Authorization': 'Bearer local-secret'}) as client:
        async def request():
            return await client.post('/v1/audio/transcriptions', data={'model': 'local-whisper'},
                                     files={'file': ('audio', b'audio')})

        active = asyncio.create_task(request())
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            busy = await request()
            assert busy.status_code == 503 and busy.headers['Retry-After'] == '2'
        finally:
            release.set()
        assert (await active).status_code == 200
        assert (await request()).status_code == 200


def test_whisper_provider_overrides_legacy_captions_on_both_platforms():
    router = build_bot({'adapter': 'attendee', 'base_url': 'http://attendee', 'api_key': 'k',
                   'transcript_source': 'whisper',
                   'transcription_settings': {'meeting_closed_captions': {}}, 'whisper_language': 'vi'})
    for bot in router._bots.values():
        assert bot._transcription == {'openai': {'model': 'local-whisper', 'language': 'vi'}}
        assert bot._source == 'whisper' and bot._final_segments
    assert router._bots['zoom']._options['zoom_settings']['sdk'] == 'web'


async def test_whisper_transcript_waits_for_last_audio_and_emits_each_final_once():
    polls = 0
    created = []
    transcript_reads = 0

    def handler(request):
        nonlocal polls, transcript_reads
        if request.method == 'POST':
            created.append(json.loads(request.content))
            return httpx.Response(201, json={'id': 'bot_1'})
        if request.url.path.endswith('/transcript'):
            transcript_reads += 1
            text = 'Câu cuối sau khi bot rời họp.' if polls >= 4 else 'Xin chào.'
            return httpx.Response(200, json=[{'speaker_name': 'Lan', 'speaker_uuid': 'p1',
                'timestamp_ms': 2000 if polls >= 4 else 1000, 'duration_ms': 900,
                'transcription': {'transcript': text, 'language': 'vi'}}])
        polls += 1
        return httpx.Response(200, json={'state': 'joined_recording' if polls == 1 else 'post_processing',
                                         'transcription_state': 'complete' if polls >= 4 else 'in_progress'})

    async with httpx.AsyncClient(base_url='http://attendee', transport=httpx.MockTransport(handler)) as client:
        bot = AttendeeBot('http://attendee', 'k', client=client, poll_interval_s=0.001,
                          state_every_s=0, final_segments=True, transcript_source='whisper',
                          transcription_settings={'openai': {'model': 'local-whisper'}})
        await bot.join('m1', 'https://meet.google.com/abc-defg-hij')
        events = [event async for event in bot.events('m1')]
        segments = [segment async for segment in bot.segments('m1')]
    assert polls == 4 and transcript_reads == 4
    assert [event.type for event in events] == ['joined', 'ended']
    assert [segment.text for segment in segments] == ['Xin chào.', 'Câu cuối sau khi bot rời họp.']
    assert all(segment.source == 'whisper' and segment.is_final and segment.speaker == 'Lan' for segment in segments)
    assert all(segment.lang == 'vi' for segment in segments)
    assert created[0]['transcription_settings'] == {'openai': {'model': 'local-whisper'}}


async def test_audio_transcription_failure_does_not_generate_minutes():
    polls = 0

    def handler(request):
        nonlocal polls
        if request.method == 'POST':
            return httpx.Response(201, json={'id': 'bot_1'})
        if request.url.path.endswith('/transcript'):
            return httpx.Response(200, json=[])
        polls += 1
        return httpx.Response(200, json={'state': 'joined_recording' if polls == 1 else 'ended',
                                         'transcription_state': 'failed'})

    async with httpx.AsyncClient(base_url='http://attendee', transport=httpx.MockTransport(handler)) as client:
        bot = AttendeeBot('http://attendee', 'k', client=client, poll_interval_s=0.001,
                          state_every_s=0, final_segments=True)
        await bot.join('m1', 'https://meet.google.com/abc-defg-hij')
        events = [event async for event in bot.events('m1')]
    assert [event.type for event in events] == ['joined', 'failed']


def test_attendee_patch_is_idempotent_and_uses_actual_sample_rate(monkeypatch):
    path = Path(__file__).resolve().parents[2] / 'infra/scripts/attendee/patch_whisper.py'
    spec = importlib.util.spec_from_file_location('patch_whisper', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = '''class Controller:
    def non_streaming_audio_utterance_size_limit(self):
        return 19200000
    def non_streaming_audio_silence_duration_limit(self):
        return 3
'''
    patched = module.patch(source)
    assert module.patch(patched) == patched
    namespace = {'os': os, 'TranscriptionProviders': SimpleNamespace(OPENAI=1)}
    exec(compile(ast.parse(patched), '<patch>', 'exec'), namespace)
    controller = namespace['Controller']()
    controller.get_recording_transcription_provider = lambda: 1
    controller.get_per_participant_audio_sample_rate = lambda: 48000
    monkeypatch.setenv('MEETMIND_LOCAL_WHISPER', '1')
    monkeypatch.setenv('WHISPER_CHUNK_SECONDS', '5')
    monkeypatch.setenv('WHISPER_SILENCE_SECONDS', '0.8')
    assert controller.non_streaming_audio_utterance_size_limit() == 480000
    assert controller.non_streaming_audio_silence_duration_limit() == 0.8
    monkeypatch.delenv('MEETMIND_LOCAL_WHISPER')
    assert controller.non_streaming_audio_utterance_size_limit() == 19200000
    assert controller.non_streaming_audio_silence_duration_limit() == 3

    provider = 'if True:\n        transcription = {"transcript": result.get("text", "")}\n'
    patched_provider = module.patch_provider(provider)
    assert module.patch_provider(patched_provider) == patched_provider
    data = {'result': {'text': 'Hello', 'language': 'en'}}
    exec(patched_provider, data)
    assert data['transcription'] == {'transcript': 'Hello', 'language': 'en'}
