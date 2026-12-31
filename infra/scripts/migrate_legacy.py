from pathlib import Path
import argparse

ROOT = Path(__file__).resolve().parents[2]
MOVES = [
    ('backend/.env', 'infra/config/env/api/api.env'),
    ('backend/config/config.yaml', 'infra/config/api/runtime.yaml'),
    ('backend/config/config.local.yaml', 'infra/config/api/local.yaml'),
    ('backend/data', '.local/api'),
    ('attendee-src', 'infra/attendee/upstream'),
]


def migrate(apply: bool = False) -> int:
    planned = _planned_moves()
    _check_no_conflicts(planned)
    _print_moves(planned, apply)
    if apply:
        _move(planned)
        if planned:
            _update_old_paths()
    return len(planned)


def _planned_moves() -> list[tuple[Path, Path]]:
    planned = []
    for source_name, target_name in MOVES:
        source = ROOT / source_name
        target = ROOT / target_name
        if source.exists():
            planned.append((source, target))
    return planned


def _check_no_conflicts(planned: list[tuple[Path, Path]]) -> None:
    conflicts = []
    for _, target in planned:
        if target.exists():
            relative_target = target.relative_to(ROOT)
            conflicts.append(str(relative_target))
    if conflicts:
        names = ', '.join(conflicts)
        raise RuntimeError('Compare legacy state manually; destinations already exist: ' + names)


def _print_moves(planned: list[tuple[Path, Path]], apply: bool) -> None:
    verb = 'Would move'
    if apply:
        verb = 'Move'
    for source, target in planned:
        print(f'{verb}: {source.relative_to(ROOT)} -> {target.relative_to(ROOT)}')


def _move(planned: list[tuple[Path, Path]]) -> None:
    for source, target in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)


def _update_old_paths() -> None:
    env = ROOT / 'infra/config/env/api/api.env'
    if not env.exists():
        return
    text = env.read_text()
    text = text.replace('config/config.local.yaml', 'infra/config/api/local.yaml')
    text = text.replace('config/config.yaml', 'infra/config/api/local.yaml')
    text = text.replace('sqlite+aiosqlite:///./data/', 'sqlite+aiosqlite:///./.local/api/')
    env.write_text(text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Move ignored local state from an older checkout; never overwrite an existing destination.')
    parser.add_argument('--apply', action='store_true')
    options = parser.parse_args()
    migrate(options.apply)
