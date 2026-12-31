from __future__ import annotations
import argparse
import io
import json
from pathlib import Path
import subprocess
import time
import urllib.request
import uuid

API_PROGRAM = '''from pathlib import Path
import uvicorn
from meetmind.app.main import create_app
from meetmind.app.settings import Settings, DEFAULT_CONFIG
settings=Settings(_env_file=None,database_url='sqlite+aiosqlite:////tmp/smoke.db',data_dir=Path('/tmp/data'),jwt_secret='image-smoke-test-only-12345678901234567890')
uvicorn.run(create_app(settings,DEFAULT_CONFIG),host='0.0.0.0',port=8000)
'''
REACH_API_PROGRAM = "fetch('http://api:8000/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CONVERT_PROGRAM = '''import asyncio,sys
from meetmind.integrations.docproc.libreoffice_client import LibreOfficeProcessor
result=asyncio.run(LibreOfficeProcessor().process('test.docx',sys.stdin.buffer.read()))
assert result.page_count == 1 and result.pdf.startswith(b'%PDF')
print('OFFICE_CONVERSION=PASS')
'''
BRIDGE_PROGRAM = """import httpx
response=httpx.get('http://transcription:8178/health',timeout=10)
response.raise_for_status()
assert response.json()['streaming']
"""


def run(*args: str, input_bytes: bytes | None = None):
    return subprocess.run(list(args), check=True, capture_output=True, input=input_bytes)


def wait(url: str, timeout: int = 90):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                return response.read()
        except OSError:
            time.sleep(.5)
    raise RuntimeError('Container did not become ready: ' + url)


def main():
    parser = argparse.ArgumentParser(description='Smoke-test built runtime images without touching the deployment database or credentials.')
    parser.add_argument('--model-cache', type=Path, help='Existing Hugging Face cache; mounted read-only, offline')
    options = parser.parse_args()

    containers = []
    network = 'meetmind-smoke-' + uuid.uuid4().hex[:8]
    run('docker', 'network', 'create', network)
    try:
        common = ['--network', network, '--read-only', '--cap-drop', 'ALL',
                  '--security-opt', 'no-new-privileges:true', '--tmpfs', '/tmp:mode=1777']
        api = _check_api_and_web(common, containers)
        _check_office_conversion(common)
        report = {'api_http': 'pass', 'web_http': 'pass', 'nonroot_office_conversion': 'pass'}

        if options.model_cache:
            _check_transcription(common, containers, api, options.model_cache)
            report['transcription_offline_models'] = 'pass'
            report['bridge_service_dns'] = 'pass'
        print(json.dumps(report))
    finally:
        _remove(containers, network)


def _check_api_and_web(common: list[str], containers: list[str]) -> str:
    api = _start_container(*common, '--network-alias', 'api', '-p', '127.0.0.1:18000:8000',
                           '--entrypoint', 'python', 'meetmind/api:local', '-c', API_PROGRAM)
    containers.append(api)
    wait('http://localhost:18000/api/health')

    web = _start_container(*common, '--network-alias', 'web', '-p', '127.0.0.1:13000:3000', 'meetmind/web:local')
    containers.append(web)
    wait('http://localhost:13000/login')

    run('docker', 'exec', web, 'node', '-e', REACH_API_PROGRAM)
    return api


def _start_container(*arguments: str) -> str:
    result = run('docker', 'run', '--rm', '-d', *arguments)
    return result.stdout.decode().strip()


def _check_office_conversion(common: list[str]) -> None:
    # Check office conversion with the exact non-root/read-only constraints used for runtime.
    from docx import Document
    document = Document()
    document.add_paragraph('MeetMind container conversion test')
    payload = io.BytesIO()
    document.save(payload)

    result = run('docker', 'run', '--rm', '-i', *common, '--entrypoint', 'python',
                 'meetmind/api:local', '-c', CONVERT_PROGRAM, input_bytes=payload.getvalue())
    assert b'OFFICE_CONVERSION=PASS' in result.stdout


def _check_transcription(common: list[str], containers: list[str], api: str, model_cache: Path) -> None:
    cache = model_cache.resolve()
    if not cache.is_dir():
        raise ValueError('Model cache does not exist')

    service = _start_container(*common, '--network-alias', 'transcription', '-p', '127.0.0.1:18178:8178',
                               '--mount', f'type=bind,source={cache},target=/models,readonly',
                               '-e', 'HF_HUB_OFFLINE=1', '-e', 'WHISPER_API_KEY=image-smoke-only',
                               'meetmind/transcription:local')
    containers.append(service)

    health_body = wait('http://localhost:18178/health', 120)
    health = json.loads(health_body)
    assert health['streaming'] and health['realtime_model'] == 'base'

    import httpx
    response = httpx.post('http://localhost:18178/v1/realtime/sessions', json={},
                          headers={'Authorization': 'Bearer image-smoke-only'}, timeout=10)
    response.raise_for_status()
    run('docker', 'exec', api, 'python', '-c', BRIDGE_PROGRAM)


def _remove(containers: list[str], network: str) -> None:
    for container in containers:
        subprocess.run(['docker', 'stop', '--time', '5', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(['docker', 'network', 'rm', network], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    main()
