"""Move ignored local state from an older checkout; never overwrite an existing destination."""
from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parents[1]
MOVES = [
    ('backend/.env', 'config/env/api.env'),
    ('backend/config/config.yaml', 'config/api/runtime.yaml'),
    ('backend/config/config.local.yaml', 'config/api/local.yaml'),
    ('backend/data', '.local/api'),
    ('attendee-src', 'third_party/attendee'),
]


def migrate(apply: bool = False) -> int:
    planned = [(ROOT / source, ROOT / target) for source, target in MOVES if (ROOT / source).exists()]
    conflicts = [target.relative_to(ROOT) for _, target in planned if target.exists()]
    if conflicts:
        raise RuntimeError('Compare legacy state manually; destinations already exist: ' + ', '.join(map(str,conflicts)))
    for source, target in planned:
        print(f'{"Move" if apply else "Would move"}: {source.relative_to(ROOT)} -> {target.relative_to(ROOT)}')
    if apply:
        for source, target in planned:
            target.parent.mkdir(parents=True, exist_ok=True)
            source.rename(target)
        env = ROOT / 'config/env/api.env'
        if env.exists() and planned:
            text = env.read_text().replace('config/config.local.yaml','config/api/local.yaml').replace('config/config.yaml','config/api/local.yaml')
            text = text.replace('sqlite+aiosqlite:///./data/', 'sqlite+aiosqlite:///./.local/api/')
            env.write_text(text)
    return len(planned)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    migrate(parser.parse_args().apply)
