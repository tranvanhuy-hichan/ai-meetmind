"""Ensure existing local dependencies are running; never provision or replace their data."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.parse import urlsplit
import urllib.request

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
LOCAL = {'localhost', '127.0.0.1', '::1', 'host.docker.internal'}


def tcp_ready(host: str, port: int) -> bool:
    try:
        with socket.create_connection(('localhost' if host == 'host.docker.internal' else host, port), timeout=2):
            return True
    except OSError:
        return False


def http_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def ensure(name, ready, start, timeout=30):
    if not ready():
        print(f'Khởi động {name}…', flush=True)
        start()
        until = time.monotonic() + timeout
        while not ready():
            if time.monotonic() >= until:
                raise SystemExit(f'{name} chưa sẵn sàng sau {timeout} giây')
            time.sleep(.5)
    print(f'{name}: sẵn sàng', flush=True)


def start_unit(unit: str, user: bool = False):
    args = ['systemctl', *(['--user'] if user else []), '--no-ask-password', 'start', unit]
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        scope = 'user' if user else 'system'
        raise SystemExit(f'Không khởi động được {unit} ({scope}). Cần cấp quyền quản lý dịch vụ này một lần trên máy.')


def postgres_unit(port: int, values: dict) -> str:
    if values.get('POSTGRES_SYSTEMD_UNIT'):
        return values['POSTGRES_SYSTEMD_UNIT']
    try:
        result = subprocess.run(['pg_lsclusters', '--no-header'], capture_output=True, text=True)
        for row in result.stdout.splitlines():
            fields = row.split()
            if len(fields) >= 3 and fields[2] == str(port):
                return f'postgresql@{fields[0]}-{fields[1]}.service'
    except FileNotFoundError:
        pass
    return 'postgresql.service'


def minio_start(values: dict):
    unit = values.get('MINIO_SYSTEMD_UNIT') or 'minio.service'
    result = subprocess.run(['systemctl', '--user', 'show', unit, '--property=LoadState', '--value'],
                            capture_output=True, text=True)
    start_unit(unit, user=result.stdout.strip() == 'loaded')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['host', 'bridge'], default='host')
    mode = parser.parse_args().mode
    values = {**dotenv_values(ROOT / '.env'), **os.environ}
    ensure('Docker', lambda: subprocess.run(['docker', 'info'], capture_output=True).returncode == 0,
           lambda: start_unit(values.get('DOCKER_SYSTEMD_UNIT') or 'docker.service'))
    database = urlsplit((values.get('DOCKER_DATABASE_URL') if mode == 'bridge' else None) or values['DATABASE_URL'])
    if database.scheme.startswith('postgres'):
        host, port = database.hostname or 'localhost', database.port or 5432
        def start_database():
            if host not in LOCAL:
                raise SystemExit('PostgreSQL ngoài máy chưa truy cập được; kiểm tra địa chỉ DATABASE_URL')
            start_unit(postgres_unit(port, values))
        ensure('PostgreSQL', lambda: tcp_ready(host, port), start_database)
    endpoint = ((values.get('DOCKER_MINIO_ENDPOINT') if mode == 'bridge' else None) or values['MINIO_ENDPOINT'])
    parsed = urlsplit(endpoint if '://' in endpoint else 'http://' + endpoint)
    host = parsed.hostname or 'localhost'
    url = f'{parsed.scheme}://{parsed.netloc}/minio/health/live'
    if host == 'host.docker.internal':
        url = url.replace('host.docker.internal', 'localhost')
    def start_storage():
        if host not in LOCAL:
            raise SystemExit('MinIO ngoài máy chưa truy cập được; kiểm tra MINIO_ENDPOINT')
        minio_start(values)
    ensure('MinIO', lambda: http_ready(url), start_storage)


if __name__ == '__main__':
    main()
