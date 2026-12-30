"""Smoke-test built runtime images without touching the deployment database or credentials."""
from __future__ import annotations
import argparse
import io
import json
from pathlib import Path
import subprocess
import time
import urllib.request
import uuid


def run(*args: str, **kwargs):
    return subprocess.run(list(args), check=True, capture_output=True, **kwargs)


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-cache', type=Path, help='Existing Hugging Face cache; mounted read-only, offline')
    options = parser.parse_args()
    containers = []
    network = 'meetmind-smoke-' + uuid.uuid4().hex[:8]
    run('docker', 'network', 'create', network)
    try:
        code = '''from pathlib import Path
import uvicorn
from meetmind.app.main import create_app
from meetmind.app.settings import Settings, DEFAULT_CONFIG
settings=Settings(_env_file=None,database_url='sqlite+aiosqlite:////tmp/smoke.db',data_dir=Path('/tmp/data'),jwt_secret='image-smoke-test-only-12345678901234567890')
uvicorn.run(create_app(settings,DEFAULT_CONFIG),host='0.0.0.0',port=8000)
'''
        common = ['--network', network, '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', '--tmpfs', '/tmp:mode=1777']
        api = run('docker', 'run', '--rm', '-d', *common, '--network-alias', 'api', '-p', '127.0.0.1:18000:8000',
                  '--entrypoint', 'python', 'meetmind/api:local', '-c', code).stdout.decode().strip()
        containers.append(api)
        wait('http://localhost:18000/api/health')
        web = run('docker', 'run', '--rm', '-d', *common, '--network-alias', 'web', '-p', '127.0.0.1:13000:3000', 'meetmind/web:local').stdout.decode().strip()
        containers.append(web)
        wait('http://localhost:13000/login')
        run('docker', 'exec', web, 'node', '-e',
            "fetch('http://api:8000/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))")
        # Check office conversion with the exact non-root/read-only constraints used for runtime.
        from docx import Document
        document = Document()
        document.add_paragraph('MeetMind container conversion test')
        payload = io.BytesIO()
        document.save(payload)
        convert = '''import asyncio,sys
from meetmind.integrations.docproc.libreoffice_client import LibreOfficeProcessor
result=asyncio.run(LibreOfficeProcessor().process('test.docx',sys.stdin.buffer.read()))
assert result.page_count == 1 and result.pdf.startswith(b'%PDF')
print('OFFICE_CONVERSION=PASS')
'''
        result = run('docker', 'run', '--rm', '-i', *common, '--entrypoint', 'python',
                     'meetmind/api:local', '-c', convert, input=payload.getvalue())
        assert b'OFFICE_CONVERSION=PASS' in result.stdout
        report = {'api_http': 'pass', 'web_http': 'pass', 'nonroot_office_conversion': 'pass'}
        if options.model_cache:
            cache = options.model_cache.resolve()
            if not cache.is_dir():
                raise ValueError('Model cache does not exist')
            service = run('docker', 'run', '--rm', '-d', *common, '--network-alias', 'transcription', '-p', '127.0.0.1:18178:8178',
                          '--mount', f'type=bind,source={cache},target=/models,readonly',
                          '-e', 'HF_HUB_OFFLINE=1', '-e', 'WHISPER_API_KEY=image-smoke-only',
                          'meetmind/transcription:local').stdout.decode().strip()
            containers.append(service)
            health = json.loads(wait('http://localhost:18178/health', 120))
            assert health['streaming'] and health['realtime_model'] == 'base'
            import httpx
            response = httpx.post('http://localhost:18178/v1/realtime/sessions', json={},
                                  headers={'Authorization': 'Bearer image-smoke-only'}, timeout=10)
            response.raise_for_status()
            bridge = """import httpx
response=httpx.get('http://transcription:8178/health',timeout=10)
response.raise_for_status()
assert response.json()['streaming']
"""
            run('docker', 'exec', api, 'python', '-c', bridge)
            report['transcription_offline_models'] = 'pass'
            report['bridge_service_dns'] = 'pass'
        print(json.dumps(report))
    finally:
        for container in containers:
            subprocess.run(['docker', 'stop', '--time', '5', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(['docker', 'network', 'rm', network], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == '__main__':
    main()
