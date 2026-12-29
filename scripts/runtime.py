"""Small deployment operations; subprocess arguments are always passed without a shell."""
from __future__ import annotations
import json
import subprocess
import socket
import sys
import urllib.request

API_SERVICES = ['api-1', 'api-2']


def configuration(argv: list[str]) -> dict:
    result = subprocess.run([*argv, 'config', '--format', 'json'], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def main() -> None:
    action = sys.argv[1]
    if action == 'status':
        for service, url in [('api', 'http://localhost:8000/api/health'), ('web', 'http://localhost:3000/login'),
                             ('transcription', 'http://localhost:8178/health'), ('ollama', 'http://localhost:11434/api/version')]:
            try:
                with urllib.request.urlopen(url, timeout=3) as response:
                    print(f'{service}: {response.status} ({url})')
            except OSError:
                print(f'{service}: unavailable ({url})')
        return
    split = sys.argv.index('--')
    config = configuration(sys.argv[split + 1:])
    if action == 'ready':
        argv = sys.argv[split + 1:]
        services = ['transcription', 'redis', *API_SERVICES, 'gateway', 'web']
        token = config['services'].get('cloudflared', {}).get('environment', {}).get('TUNNEL_TOKEN')
        if token:
            services.append('cloudflared')
        api_id = None
        for service in services:
            result = subprocess.run([*argv, 'ps', '-q', service], check=True, capture_output=True, text=True)
            ids = result.stdout.split()
            if not ids:
                raise SystemExit(f'{service}: container chưa chạy')
            details = json.loads(subprocess.run(['docker', 'inspect', ids[0]], check=True,
                                                capture_output=True, text=True).stdout)[0]
            state = details['State']
            if not state['Running'] or state.get('Health', {}).get('Status', 'healthy') != 'healthy':
                raise SystemExit(f'{service}: chưa sẵn sàng; xem make logs')
            print(f'{service}: sẵn sàng')
            if service == API_SERVICES[0]:
                api_id = ids[0]
        check_attendee = """import os,httpx
response=httpx.get(os.environ['ATTENDEE_URL'].rstrip('/')+'/api/v1/bots',
    headers={'Authorization':'Token '+os.environ['ATTENDEE_API_KEY']},timeout=10)
response.raise_for_status()
"""
        result = subprocess.run(['docker', 'exec', api_id, 'python', '-c', check_attendee], capture_output=True)
        if result.returncode:
            raise SystemExit('Attendee chưa sẵn sàng hoặc API key không hợp lệ; xem make attendee-logs')
        vendor = subprocess.run(['docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project=meetmind-attendee'],
                                check=True, capture_output=True, text=True).stdout.split()
        if not vendor:
            raise SystemExit('Attendee chưa chạy')
        details = json.loads(subprocess.run(['docker', 'inspect', *vendor], check=True,
                                            capture_output=True, text=True).stdout)
        running = {d['Config']['Labels'].get('com.docker.compose.service') for d in details if d['State']['Running']}
        required = {'attendee-app-local', 'attendee-worker-local', 'attendee-scheduler-local', 'postgres', 'redis'}
        if not required.issubset(running):
            raise SystemExit('Attendee còn thiếu dịch vụ: ' + ', '.join(sorted(required - running)))
        print('Attendee: API, worker, scheduler, PostgreSQL và Redis sẵn sàng')
        print('Hệ thống đã sẵn sàng. Mở: ' + config['services'][API_SERVICES[0]]['environment'].get('MEETMIND_APP_URL', 'http://localhost:3000'))
        return
    if action == 'tunnel':
        token = config['services']['cloudflared']['environment'].get('TUNNEL_TOKEN')
        if not token:
            if '--optional' in sys.argv[2:split]:
                print('Tunnel skipped: CLOUDFLARE_TUNNEL_TOKEN is not configured')
                return
            raise SystemExit('Điền CLOUDFLARE_TUNNEL_TOKEN trong .env trước khi chạy tunnel')
        subprocess.run([*sys.argv[split + 1:], 'up', '-d', 'cloudflared'], check=True)
        return
    if action == 'network':
        name = config['networks']['runtime']['name']
        found = subprocess.run(['docker', 'network', 'inspect', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if found.returncode:
            subprocess.run(['docker', 'network', 'create', name], check=True, stdout=subprocess.DEVNULL)
        return
    if action == 'check-port':
        service = sys.argv[2]
        argv = sys.argv[split + 1:]
        owned = set()
        result = subprocess.run([*argv, 'ps', '-q', service], capture_output=True, text=True, check=True)
        for container_id in result.stdout.split():
            details = json.loads(subprocess.run(['docker', 'inspect', container_id], check=True,
                                                capture_output=True, text=True).stdout)[0]
            if details['State']['Running']:
                for bindings in details['NetworkSettings']['Ports'].values():
                    owned.update(int(b['HostPort']) for b in bindings or [])
        for binding in config['services'][service].get('ports', []):
            port = int(binding['published'])
            if port in owned:
                continue
            host = binding.get('host_ip') or '127.0.0.1'
            if host == '0.0.0.0': host = '127.0.0.1'
            if host == '::': host = '::1'
            family = socket.AF_INET6 if ':' in host else socket.AF_INET
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                if probe.connect_ex((host, port)) == 0:
                    raise SystemExit(f'Cổng {port} đang được tiến trình khác sử dụng. '
                                     'Nếu đang chạy make whisper-local, dừng terminal đó trước khi chạy Whisper bằng Docker. '
                                     'Không có tiến trình nào bị tự động dừng.')
        return
    if action == 'prepare':
        service = sys.argv[2]
        key = {API_SERVICES[0]: 'api-data', 'transcription': 'transcription-models'}[service]
        volume = config['volumes'][key]['name']
        spec = config['services'][service]
        uid = spec['build']['args']['APP_UID']
        gid = spec['build']['args']['APP_GID']
        # One-off init fixes ownership for volumes created by the previous root containers.
        # The running services stay non-root; no host directories are mounted here.
        program = '''import os,sys
uid,gid=int(sys.argv[1]),int(sys.argv[2])
for base, dirs, files in os.walk('/volume', followlinks=False):
    for path in [base, *[os.path.join(base,n) for n in dirs+files]]:
        stat=os.lstat(path)
        if stat.st_uid != uid or stat.st_gid != gid: os.lchown(path,uid,gid)
'''
        subprocess.run(['docker', 'run', '--rm', '--user', '0', '--entrypoint', 'python',
                        '--mount', f'type=volume,source={volume},target=/volume',
                        spec['image'], '-c', program, str(uid), str(gid)], check=True)
        print(f'Volume ready: {volume}')
        return
    raise SystemExit('Unknown runtime operation')


if __name__ == '__main__':
    main()
