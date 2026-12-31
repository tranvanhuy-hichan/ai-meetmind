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

ROOT = Path(__file__).resolve().parents[2]
LOCAL = {'localhost', '127.0.0.1', '::1', 'host.docker.internal'}


def tcp_ready(host: str, port: int) -> bool:
    if host == 'host.docker.internal':
        host = 'localhost'
    try:
        with socket.create_connection((host, port), timeout=2):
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
    command = ['systemctl']
    if user:
        command.append('--user')
    command += ['--no-ask-password', 'start', unit]

    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        scope = 'system'
        if user:
            scope = 'user'
        raise SystemExit(f'Không khởi động được {unit} ({scope}). Cần cấp quyền quản lý dịch vụ này một lần trên máy.')


def postgres_unit(port: int, values: dict) -> str:
    if values.get('POSTGRES_SYSTEMD_UNIT'):
        return values['POSTGRES_SYSTEMD_UNIT']
    try:
        result = subprocess.run(['pg_lsclusters', '--no-header'], capture_output=True, text=True)
        for row in result.stdout.splitlines():
            fields = row.split()
            if len(fields) >= 3 and fields[2] == str(port):
                version = fields[0]
                cluster = fields[1]
                return f'postgresql@{version}-{cluster}.service'
    except FileNotFoundError:
        pass
    return 'postgresql.service'


def minio_start(values: dict):
    unit = values.get('MINIO_SYSTEMD_UNIT') or 'minio.service'
    command = ['systemctl', '--user', 'show', unit, '--property=LoadState', '--value']
    result = subprocess.run(command, capture_output=True, text=True)
    is_user_unit = result.stdout.strip() == 'loaded'
    start_unit(unit, user=is_user_unit)


def main():
    parser = argparse.ArgumentParser(description='Ensure existing local dependencies are running; never provision or replace their data.')
    parser.add_argument('--mode', choices=['host', 'bridge'], default='host')
    mode = parser.parse_args().mode

    values = {**dotenv_values(ROOT / 'infra/config/env/main/main.env'), **os.environ}
    _ensure_docker(values)
    _ensure_database(values, mode)
    _ensure_storage(values, mode)


def _ensure_docker(values: dict) -> None:
    def docker_ready() -> bool:
        result = subprocess.run(['docker', 'info'], capture_output=True)
        return result.returncode == 0

    def start_docker() -> None:
        unit = values.get('DOCKER_SYSTEMD_UNIT') or 'docker.service'
        start_unit(unit)

    ensure('Docker', docker_ready, start_docker)


def _ensure_database(values: dict, mode: str) -> None:
    database_url = _setting(values, mode, 'DOCKER_DATABASE_URL', 'DATABASE_URL')
    database = urlsplit(database_url)
    if not database.scheme.startswith('postgres'):
        return

    host = database.hostname or 'localhost'
    port = database.port or 5432

    def database_ready() -> bool:
        return tcp_ready(host, port)

    def start_database() -> None:
        if host not in LOCAL:
            raise SystemExit('PostgreSQL ngoài máy chưa truy cập được; kiểm tra địa chỉ DATABASE_URL')
        start_unit(postgres_unit(port, values))

    ensure('PostgreSQL', database_ready, start_database)


def _ensure_storage(values: dict, mode: str) -> None:
    endpoint = _setting(values, mode, 'DOCKER_MINIO_ENDPOINT', 'MINIO_ENDPOINT')
    if '://' not in endpoint:
        endpoint = 'http://' + endpoint
    parsed = urlsplit(endpoint)
    host = parsed.hostname or 'localhost'

    health_url = f'{parsed.scheme}://{parsed.netloc}/minio/health/live'
    if host == 'host.docker.internal':
        health_url = health_url.replace('host.docker.internal', 'localhost')

    def storage_ready() -> bool:
        return http_ready(health_url)

    def start_storage() -> None:
        if host not in LOCAL:
            raise SystemExit('MinIO ngoài máy chưa truy cập được; kiểm tra MINIO_ENDPOINT')
        minio_start(values)

    ensure('MinIO', storage_ready, start_storage)


def _setting(values: dict, mode: str, bridge_key: str, key: str) -> str:
    if mode == 'bridge' and values.get(bridge_key):
        return values[bridge_key]
    return values[key]


if __name__ == '__main__':
    main()
