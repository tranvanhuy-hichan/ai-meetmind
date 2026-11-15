"""Exercise the worker's actual WebSocket transport with one second of silent PCM."""
import base64
import logging
import os
import time

import requests

from accounts.models import User
from bots.models import Credentials, Project
from bots.bot_controller.bot_websocket_client import BotWebsocketClient

if not os.getenv('OPENAI_BASE_URL') or os.getenv('OPENAI_MODEL_NAME') != 'local-whisper':
    raise RuntimeError('Local Whisper is not configured in this Attendee container')
user = User.objects.get(email='meetmind@localhost')
project = Project.objects.filter(organization=user.organization).first()
credential = project.credentials.get(credential_type=Credentials.CredentialTypes.OPENAI)
base = os.environ['OPENAI_BASE_URL'].removesuffix('/v1').rstrip('/')
http = requests.Session()
http.headers['Authorization'] = 'Bearer ' + credential.get_credentials()['api_key']
response = http.post(base + '/v1/realtime/sessions', json={}, timeout=10)
response.raise_for_status()
session = response.json()
path = base + '/v1/realtime/sessions/' + session['id']
url = base.replace('https://', 'wss://').replace('http://', 'ws://')
# The scoped session token is transport authentication; keep it out of diagnostic logs.
logging.getLogger('bots.bot_controller.bot_websocket_client').setLevel(logging.WARNING)
client = BotWebsocketClient(url + '/v1/realtime/audio/' + session['id'] + '?token=' + session['token'], lambda _: None)
try:
    client.start()
    for _ in range(10):
        client.send_async({'trigger': 'realtime_audio.per_participant', 'data': {
            'participant_uuid': 'check', 'participant_name': 'Kiểm tra Whisper', 'sample_rate': 16000,
            'timestamp_ms': int(time.time() * 1000), 'chunk': base64.b64encode(bytes(3200)).decode()}})
        time.sleep(.1)
    until = time.monotonic() + 10
    while time.monotonic() < until:
        response = http.get(path, timeout=10)
        response.raise_for_status()
        result = response.json()
        if result['audio_received_ms'] >= 1000:
            break
        time.sleep(.1)
    else:
        raise RuntimeError('Whisper did not receive all audio frames from the worker')
    client.cleanup()
    response = http.post(path + '/finish', timeout=10)
    response.raise_for_status()
    print('OK: Attendee worker streamed 1000 ms of PCM to local Whisper via WebSocket')
finally:
    client.cleanup()
    http.delete(path, timeout=10).raise_for_status()
