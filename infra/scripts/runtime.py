from __future__ import annotations
import json
import subprocess
import socket
import sys
import urllib.request

API_SERVICES = ['api-1']
STATUS_URLS = [
    ('api', 'http://localhost:8000/api/health'),
    ('web', 'http://localhost:3000/login'),
    ('transcription', 'http://localhost:8178/health'),
    ('ollama', 'http://localhost:11434/api/version'),
]
ATTENDEE_SERVICES = {'attendee-app-local', 'attendee-worker-local', 'attendee-scheduler-local', 'postgres', 'redis'}
CHECK_ATTENDEE_PROGRAM = """import os,httpx
response=httpx.get(os.environ['ATTENDEE_URL'].rstrip('/')+'/api/v1/bots',
    headers={'Authorization':'Token '+os.environ['ATTENDEE_API_KEY']},timeout=10)
response.raise_for_status()
"""
FIX_OWNERSHIP_PROGRAM = '''import os,sys
uid,gid=int(sys.argv[1]),int(sys.argv[2])
for base, dirs, files in os.walk('/volume', followlinks=False):
    for path in [base, *[os.path.join(base,n) for n in dirs+files]]:
        stat=os.lstat(path)
        if stat.st_uid != uid or stat.st_gid != gid: os.lchown(path,uid,gid)
'''


def configuration(argv: list[str]) -> dict:
    result = subprocess.run([*argv, 'config', '--format', 'json'], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def main() -> None:
    action = sys.argv[1]
    if action == 'status':
        _print_status()
        return

    split = sys.argv.index('--')
    compose = sys.argv[split + 1:]
    config = configuration(compose)

    if action == 'ready':
        _check_ready(compose, config)
    elif action == 'tunnel':
        options = sys.argv[2:split]
        _start_tunnel(compose, config, options)
    elif action == 'network':
        _ensure_network(config)
    elif action == 'check-port':
        service = sys.argv[2]
        _check_ports(compose, config, service)
    elif action == 'prepare':
        service = sys.argv[2]
        _prepare_volume(config, service)
    else:
        raise SystemExit('Unknown runtime operation')


def _print_status() -> None:
    for service, url in STATUS_URLS:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                print(f'{service}: {response.status} ({url})')
        except OSError:
            print(f'{service}: unavailable ({url})')


def _check_ready(compose: list[str], config: dict) -> None:
    api_id = _check_containers(compose, config)
    _check_attendee_api(api_id)
    _check_attendee_services()

    api_environment = config['services'][API_SERVICES[0]]['environment']
    app_url = api_environment.get('MEETMIND_APP_URL', 'http://localhost:3000')
    print('Hệ thống đã sẵn sàng. Mở: ' + app_url)


def _check_containers(compose: list[str], config: dict) -> str:
    services = ['transcription', 'redis', *API_SERVICES, 'gateway', 'web']
    cloudflared = config['services'].get('cloudflared', {})
    token = cloudflared.get('environment', {}).get('TUNNEL_TOKEN')
    if token:
        services.append('cloudflared')

    api_id = None
    for service in services:
        container_ids = _container_ids(compose, service)
        if not container_ids:
            raise SystemExit(f'{service}: container chưa chạy')

        details = _inspect(container_ids[0])[0]
        state = details['State']
        health = state.get('Health', {}).get('Status', 'healthy')
        if not state['Running'] or health != 'healthy':
            raise SystemExit(f'{service}: chưa sẵn sàng; xem make logs')

        print(f'{service}: sẵn sàng')
        if service == API_SERVICES[0]:
            api_id = container_ids[0]
    return api_id


def _container_ids(compose: list[str], service: str) -> list[str]:
    result = subprocess.run([*compose, 'ps', '-q', service], check=True, capture_output=True, text=True)
    return result.stdout.split()


def _inspect(*container_ids: str) -> list[dict]:
    result = subprocess.run(['docker', 'inspect', *container_ids], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def _check_attendee_api(api_id: str) -> None:
    command = ['docker', 'exec', api_id, 'python', '-c', CHECK_ATTENDEE_PROGRAM]
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        raise SystemExit('Attendee chưa sẵn sàng hoặc API key không hợp lệ; xem make attendee-logs')


def _check_attendee_services() -> None:
    command = ['docker', 'ps', '-aq', '--filter', 'label=com.docker.compose.project=meetmind-attendee']
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    container_ids = result.stdout.split()
    if not container_ids:
        raise SystemExit('Attendee chưa chạy')

    running = set()
    for details in _inspect(*container_ids):
        if details['State']['Running']:
            labels = details['Config']['Labels']
            running.add(labels.get('com.docker.compose.service'))

    if not ATTENDEE_SERVICES.issubset(running):
        missing = sorted(ATTENDEE_SERVICES - running)
        raise SystemExit('Attendee còn thiếu dịch vụ: ' + ', '.join(missing))
    print('Attendee: API, worker, scheduler, PostgreSQL và Redis sẵn sàng')


def _start_tunnel(compose: list[str], config: dict, options: list[str]) -> None:
    token = config['services']['cloudflared']['environment'].get('TUNNEL_TOKEN')
    if not token:
        if '--optional' in options:
            print('Tunnel skipped: CLOUDFLARE_TUNNEL_TOKEN is not configured')
            return
        raise SystemExit('Điền CLOUDFLARE_TUNNEL_TOKEN trong infra/config/env/main/main.env trước khi chạy tunnel')
    subprocess.run([*compose, 'up', '-d', 'cloudflared'], check=True)


def _ensure_network(config: dict) -> None:
    name = config['networks']['runtime']['name']
    found = subprocess.run(['docker', 'network', 'inspect', name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if found.returncode:
        subprocess.run(['docker', 'network', 'create', name], check=True, stdout=subprocess.DEVNULL)


def _check_ports(compose: list[str], config: dict, service: str) -> None:
    owned_ports = _ports_of_own_containers(compose, service)
    for binding in config['services'][service].get('ports', []):
        port = int(binding['published'])
        if port in owned_ports:
            continue

        host = binding.get('host_ip') or '127.0.0.1'
        if host == '0.0.0.0':
            host = '127.0.0.1'
        if host == '::':
            host = '::1'

        if _port_in_use(host, port):
            raise SystemExit(f'Cổng {port} đang được tiến trình khác sử dụng. '
                             'Nếu đang chạy make whisper-local, dừng terminal đó trước khi chạy Whisper bằng Docker. '
                             'Không có tiến trình nào bị tự động dừng.')


def _ports_of_own_containers(compose: list[str], service: str) -> set[int]:
    ports = set()
    for container_id in _container_ids(compose, service):
        details = _inspect(container_id)[0]
        if not details['State']['Running']:
            continue
        for bindings in details['NetworkSettings']['Ports'].values():
            # Docker reports null for a port that is exposed but not published.
            for binding in bindings or []:
                ports.add(int(binding['HostPort']))
    return ports


def _port_in_use(host: str, port: int) -> bool:
    family = socket.AF_INET
    if ':' in host:
        family = socket.AF_INET6
    with socket.socket(family, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        return probe.connect_ex((host, port)) == 0


def _prepare_volume(config: dict, service: str) -> None:
    volume_keys = {API_SERVICES[0]: 'api-data', 'transcription': 'transcription-models'}
    volume_key = volume_keys[service]
    volume = config['volumes'][volume_key]['name']
    spec = config['services'][service]
    uid = spec['build']['args']['APP_UID']
    gid = spec['build']['args']['APP_GID']

    # One-off init fixes ownership for volumes created by the previous root containers.
    # The running services stay non-root; no host directories are mounted here.
    command = ['docker', 'run', '--rm', '--user', '0', '--entrypoint', 'python',
               '--mount', f'type=volume,source={volume},target=/volume',
               spec['image'], '-c', FIX_OWNERSHIP_PROGRAM, str(uid), str(gid)]
    subprocess.run(command, check=True)
    print(f'Volume ready: {volume}')


if __name__ == '__main__':
    main()
