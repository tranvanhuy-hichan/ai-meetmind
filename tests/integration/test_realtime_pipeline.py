from __future__ import annotations

import asyncio
import base64
import json
import struct
import time

import httpx
import pytest
from starlette.testclient import TestClient

from meetmind_transcription.realtime import BYTES_PER_SECOND, RealtimeSession
from meetmind.integrations.bot.attendee_bot_client import AttendeeBot
from meetmind_transcription.app import WhisperSettings, create_app
from meetmind.modules.live.models.transcript import Segment
from meetmind.integrations.speech.transcription_pool_client import TranscriptionPool, TranscriptionServer

PCM = struct.pack('<h', 4000) * 8000    # .5 seconds of non-silent PCM


def recognized(text):
    return [Segment(id='unused', meeting_id='', speaker='', start_ms=0, end_ms=500,
                    text=text, lang='vi', source='whisper')]


async def eventually(predicate, timeout=2):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(.005)


async def test_words_update_before_silence_with_one_id_and_one_final():
    async def decode(pcm, lang):
        return recognized('Xin' if len(pcm) <= len(PCM) else 'Xin chào mọi người')

    session = RealtimeSession(decode, interval=.01, silence=.5)
    try:
        session.feed('p1', 'Lan', PCM, 1000)
        await eventually(lambda: session.seq == 1)
        first = session.read(0)['events'][0]['segment']
        assert first['text'] == 'Xin' and not first['is_final']
        session.feed('p1', 'Lan', PCM, 1500)
        await eventually(lambda: session.seq == 2)
        second = session.read(1)['events'][0]['segment']
        assert second['text'] == 'Xin chào mọi người' and second['id'] == first['id']
        assert not second['is_final']    # the speaker has not paused or ended the session
        session.flush(finish=True)
        await eventually(lambda: session.finished)
        events = [e['segment'] for e in session.read(0)['events']]
        assert len(events) == 3 and sum(s['is_final'] for s in events) == 1
        assert events[-1]['id'] == first['id'] and events[-1]['speaker'] == 'Lan'
    finally:
        await session.close()


async def test_slow_inference_coalesces_partials_and_preserves_last_audio():
    entered, release = asyncio.Event(), asyncio.Event()
    sizes = []

    async def decode(pcm, lang):
        sizes.append(len(pcm))
        entered.set()
        await release.wait()
        return recognized(str(len(pcm)))

    session = RealtimeSession(decode, interval=.01, silence=2)
    try:
        session.feed('p1', 'Lan', PCM, 1000)
        await asyncio.wait_for(entered.wait(), 1)
        for i in range(5):
            session.feed('p1', 'Lan', PCM, 1500 + i * 500)
        session.flush(finish=True)
        release.set()
        await eventually(lambda: session.finished)
        assert sizes == [len(PCM), len(PCM) * 6]
        assert session.events[-1]['segment']['text'] == str(len(PCM) * 6)
        assert session.events[-1]['segment']['is_final']
    finally:
        release.set()
        await session.close()


async def test_idle_speech_finalizes_and_silence_does_not_invent_words():
    async def decode(pcm, lang):
        return recognized('Chào')
    session = RealtimeSession(decode, interval=.01, silence=.04)
    try:
        session.feed('quiet', 'Im lặng', b'\0' * len(PCM), 500)
        session.feed('p1', 'Lan', PCM, 1000)
        await eventually(lambda: any(e['segment']['is_final'] for e in session.events))
        assert all(e['segment']['speaker'] == 'Lan' for e in session.events)
    finally:
        await session.close()


class FakeEngine:
    def load(self):
        pass

    async def transcribe_pcm(self, pcm, lang):
        return recognized('Xin' if len(pcm) <= len(PCM) else 'Xin chào')


def test_audio_websocket_auth_partial_revisions_and_finish():
    app = create_app(WhisperSettings(_env_file=None, api_key='secret', partial_interval=.15), asr=FakeEngine())
    auth = {'Authorization': 'Bearer secret'}
    with TestClient(app) as client:
        assert client.post('/v1/realtime/sessions', json={}).status_code == 401
        session = client.post('/v1/realtime/sessions', json={}, headers=auth).json()
        path = '/v1/realtime/sessions/' + session['id']
        from starlette.websockets import WebSocketDisconnect
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect('/v1/realtime/audio/' + session['id'] + '?token=bad'):
                pass
        with client.websocket_connect('/v1/realtime/audio/' + session['id'] + '?token=' + session['token']) as ws:
            def send(timestamp):
                ws.send_json({'trigger': 'realtime_audio.per_participant', 'data': {
                    'participant_uuid': 'p1', 'participant_name': 'Lan', 'sample_rate': 16000,
                    'timestamp_ms': timestamp, 'chunk': base64.b64encode(PCM).decode()}})
            def poll_count(count):
                until = time.monotonic() + 2
                while time.monotonic() < until:
                    data = client.get(path, headers=auth).json()
                    if len(data['events']) >= count:
                        return data
                    time.sleep(.01)
                raise AssertionError(data)
            send(1000)
            assert poll_count(1)['events'][0]['segment']['text'] == 'Xin'
            send(1500)
            events = poll_count(2)['events']
            assert events[-1]['segment']['text'] == 'Xin chào'
            assert not events[-1]['segment']['is_final']
            assert client.post(path + '/finish', headers=auth).status_code == 200
            final = poll_count(3)['events'][-1]['segment']
            assert final['is_final'] and final['id'] == events[0]['segment']['id']
        assert client.delete(path, headers=auth).status_code == 200
        assert client.get(path, headers=auth).status_code == 404


async def test_attendee_streams_raw_audio_and_never_polls_caption_transcript():
    created = []
    polls, reads = 0, 0
    finished = False
    deleted = []

    def attendee(request):
        nonlocal polls
        if request.method == 'POST':
            created.append(json.loads(request.content))
            return httpx.Response(201, json={'id': 'bot_1'})
        assert not request.url.path.endswith('/transcript')
        polls += 1
        return httpx.Response(200, json={'state': 'joined_recording' if polls == 1 else 'post_processing'})

    def whisper(request):
        nonlocal reads, finished
        if request.method == 'DELETE':
            deleted.append(request.url.path)
            return httpx.Response(200, json={'ok': True})
        if request.url.path.endswith('/finish'):
            finished = True
            return httpx.Response(200, json={'ok': True})
        if request.method == 'POST':
            return httpx.Response(201, json={'id': 'session1', 'token': 'scoped-token'})
        reads += 1
        after = int(request.url.params.get('after', 0))
        seq = 2 if finished else 1
        seg = Segment(id='s1', meeting_id='', speaker='Lan', start_ms=0, end_ms=500,
                      text='Xin chào' if finished else 'Xin', lang='vi', source='whisper', is_final=finished)
        from dataclasses import asdict
        return httpx.Response(200, json={'cursor': seq, 'finished': finished, 'error': '',
            'events': [{'seq': seq, 'segment': asdict(seg)}] if after < seq else []})

    async with httpx.AsyncClient(base_url='http://attendee', transport=httpx.MockTransport(attendee)) as ac:
        local = TranscriptionServer('local', 'http://whisper', 'ws://whisper')
        pool = TranscriptionPool(local, 'secret', transport=httpx.MockTransport(whisper))
        bot = AttendeeBot('http://attendee', 'key', client=ac, transcription=pool, streaming=True,
                          state_every_s=0, poll_interval_s=.001)
        await bot.join('meeting1', 'https://meet.google.com/abc-defg-hij')
        events = [e async for e in bot.events('meeting1')]
        segments = [s async for s in bot.segments('meeting1')]
        await bot._runs['meeting1'].poller
    assert [e.type for e in events] == ['joined', 'ended']
    assert [s.text for s in segments] == ['Xin', 'Xin chào']
    assert not segments[0].is_final and segments[1].is_final
    assert all(s.meeting_id == 'meeting1' for s in segments)
    socket = created[0]['websocket_settings']['per_participant_audio']
    assert socket['sample_rate'] == 16000 and 'scoped-token' in socket['url']
    assert deleted == ['/v1/realtime/sessions/session1']


async def test_final_model_corrects_draft_without_creating_another_sentence():
    async def draft(pcm, lang):
        return recognized('Xin trào')
    async def final(pcm, lang):
        return recognized('Xin chào.')
    session = RealtimeSession(draft, interval=.01, silence=2, final_decode=final)
    try:
        session.feed('p1', 'Lan', PCM, 1000)
        await eventually(lambda: session.seq == 1)
        session.flush(finish=True)
        await eventually(lambda: session.finished)
        events = [e['segment'] for e in session.events]
        assert [s['text'] for s in events] == ['Xin trào', 'Xin chào.']
        assert events[0]['id'] == events[1]['id'] and events[1]['is_final']
    finally:
        await session.close()


async def test_empty_interim_does_not_erase_existing_words():
    calls = 0
    async def decode(pcm, lang):
        nonlocal calls
        calls += 1
        return recognized('Xin chào') if calls == 1 else []
    session = RealtimeSession(decode, interval=.01, silence=2)
    try:
        session.feed('p1', 'Lan', PCM, 1000)
        await eventually(lambda: session.seq == 1)
        session.feed('p1', 'Lan', PCM, 1500)
        await eventually(lambda: calls >= 2)
        assert session.seq == 1
        session.flush(finish=True)
        await eventually(lambda: session.finished)
        assert session.events[-1]['segment']['is_final']
        assert session.events[-1]['segment']['text'] == ''    # a final rejection retracts a false positive
    finally:
        await session.close()
