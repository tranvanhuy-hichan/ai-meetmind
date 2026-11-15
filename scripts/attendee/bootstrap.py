"""Prepare self-hosted Attendee settings and its recording bucket without overwriting existing keys."""
from pathlib import Path
import base64
import os
import secrets
import sys

from dotenv import dotenv_values
from minio import Minio

root = Path(__file__).resolve().parents[2]
values = {**dotenv_values(root / '.env'), **os.environ}
target = Path(sys.argv[1]) / '.env'
if not target.exists():
    rows = {
        'CREDENTIALS_ENCRYPTION_KEY': base64.urlsafe_b64encode(os.urandom(32)).decode(),
        'DJANGO_SECRET_KEY': secrets.token_urlsafe(50),
        'AWS_ACCESS_KEY_ID': values['MINIO_ACCESS_KEY'],
        'AWS_SECRET_ACCESS_KEY': values['MINIO_SECRET_KEY'],
        'AWS_DEFAULT_REGION': 'us-east-1',
        'AWS_ENDPOINT_URL': values.get('ATTENDEE_STORAGE_URL') or 'http://host.docker.internal:9000',
        'AWS_RECORDING_STORAGE_BUCKET_NAME': 'attendee',
    }
    target.write_text('\n'.join(f'{key}={value}' for key,value in rows.items()) + '\n')
    target.chmod(0o600)
client = Minio(values['MINIO_ENDPOINT'], values['MINIO_ACCESS_KEY'], values['MINIO_SECRET_KEY'], secure=False)
if not client.bucket_exists('attendee'):
    client.make_bucket('attendee')
print('Attendee environment and recording bucket ready (existing credentials preserved)')
