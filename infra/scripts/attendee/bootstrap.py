from pathlib import Path
import base64
import os
import secrets
import sys

from dotenv import dotenv_values
from minio import Minio

ROOT = Path(__file__).resolve().parents[3]
BUCKET = 'attendee'


def main() -> None:
    values = {**dotenv_values(ROOT / 'infra/config/env/main/main.env'), **os.environ}
    env = Path(sys.argv[1]) / '.env'
    if not env.exists():
        _write_env(env, values)
    _ensure_bucket(values)
    print('Attendee environment and recording bucket ready (existing credentials preserved)')


def _write_env(env: Path, values: dict) -> None:
    encryption_key = base64.urlsafe_b64encode(os.urandom(32)).decode()
    rows = {
        'CREDENTIALS_ENCRYPTION_KEY': encryption_key,
        'DJANGO_SECRET_KEY': secrets.token_urlsafe(50),
        'AWS_ACCESS_KEY_ID': values['MINIO_ACCESS_KEY'],
        'AWS_SECRET_ACCESS_KEY': values['MINIO_SECRET_KEY'],
        'AWS_DEFAULT_REGION': 'us-east-1',
        'AWS_ENDPOINT_URL': values.get('ATTENDEE_STORAGE_URL') or 'http://host.docker.internal:9000',
        'AWS_RECORDING_STORAGE_BUCKET_NAME': BUCKET,
    }
    lines = [f'{key}={value}' for key, value in rows.items()]
    env.write_text('\n'.join(lines) + '\n')
    env.chmod(0o600)


def _ensure_bucket(values: dict) -> None:
    client = Minio(values['MINIO_ENDPOINT'], values['MINIO_ACCESS_KEY'], values['MINIO_SECRET_KEY'], secure=False)
    if not client.bucket_exists(BUCKET):
        client.make_bucket(BUCKET)


if __name__ == '__main__':
    main()
