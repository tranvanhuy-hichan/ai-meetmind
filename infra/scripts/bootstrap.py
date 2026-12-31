from __future__ import annotations

from pathlib import Path
import secrets
import shutil

from migrate_legacy import migrate

ROOT = Path(__file__).resolve().parents[2]


def ensure_redis_password(env: Path) -> None:
    lines = env.read_text().splitlines()
    position = _find_redis_password_line(lines)
    if position is None:
        lines.append('REDIS_PASSWORD=' + secrets.token_hex(24))
    elif lines[position] == 'REDIS_PASSWORD=':
        lines[position] += secrets.token_hex(24)
    else:
        return
    env.write_text('\n'.join(lines) + '\n')


def _find_redis_password_line(lines: list[str]) -> int | None:
    for position, line in enumerate(lines):
        if line.startswith('REDIS_PASSWORD='):
            return position
    return None


def main() -> None:
    migrate(apply=True)

    env = ROOT / 'infra/config/env/main/main.env'
    if not env.exists():
        _create_env(env)
    ensure_redis_password(env)

    runtime_config = ROOT / 'infra/config/api/runtime.yaml'
    if not runtime_config.exists():
        shutil.copyfile(ROOT / 'infra/config/api/docker.yaml', runtime_config)

    (ROOT / 'infra/config/env').mkdir(parents=True, exist_ok=True)
    (ROOT / '.local/api').mkdir(parents=True, exist_ok=True)
    print('Configuration ready: infra/config/env/main/main.env and infra/config/api/runtime.yaml (existing values preserved)')


def _create_env(env: Path) -> None:
    template = (ROOT / 'infra/config/env/main/main.env.example').read_text()
    jwt_secret = secrets.token_hex(32)
    text = template.replace(
        'MEETMIND_JWT_SECRET=change-me-to-a-long-random-string',
        'MEETMIND_JWT_SECRET=' + jwt_secret,
    )
    env.write_text(text)
    env.chmod(0o600)


if __name__ == '__main__':
    main()
