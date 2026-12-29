"""Create missing local configuration only. Existing credentials and overrides are preserved."""
from pathlib import Path
import secrets
import shutil

from migrate_legacy import migrate

ROOT = Path(__file__).resolve().parents[1]


def ensure_redis_password(env: Path) -> None:
    """Installations made before Redis was added have no password yet."""
    lines = env.read_text().splitlines()
    for index, line in enumerate(lines):
        if line.startswith('REDIS_PASSWORD='):
            if line == 'REDIS_PASSWORD=':
                lines[index] += secrets.token_hex(24)
                break
            return
    else:
        lines.append('REDIS_PASSWORD=' + secrets.token_hex(24))
    env.write_text('\n'.join(lines) + '\n')


def main() -> None:
    migrate(apply=True)
    env = ROOT / '.env'
    if not env.exists():
        template = (ROOT / '.env.example').read_text()
        template = template.replace('MEETMIND_JWT_SECRET=change-me-to-a-long-random-string',
                                    'MEETMIND_JWT_SECRET=' + secrets.token_hex(32))
        env.write_text(template)
        env.chmod(0o600)
    ensure_redis_password(env)
    target = ROOT / 'config/api/runtime.yaml'
    if not target.exists():
        shutil.copyfile(ROOT / 'config/api/docker.yaml', target)
    (ROOT / 'config/env').mkdir(parents=True, exist_ok=True)
    (ROOT / '.local/api').mkdir(parents=True, exist_ok=True)
    print('Configuration ready: .env and config/api/runtime.yaml (existing values preserved)')


if __name__ == '__main__':
    main()
