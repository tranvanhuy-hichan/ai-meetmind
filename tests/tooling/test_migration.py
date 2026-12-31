import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def loader(tmp_path):
    spec = importlib.util.spec_from_file_location('legacy_migration', ROOT/'infra/scripts/migrate_legacy.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT = tmp_path
    return module


def test_dry_run_keeps_local_state_in_place(tmp_path):
    source = tmp_path/'backend/data'
    source.mkdir(parents=True)
    (source/'important.txt').write_text('preserve me')
    migration = loader(tmp_path)
    assert migration.migrate() == 1
    assert (source/'important.txt').read_text() == 'preserve me'
    assert not (tmp_path/'.local/api').exists()


def test_apply_preserves_data_and_normalizes_legacy_database_path(tmp_path):
    source = tmp_path/'backend'
    source.mkdir()
    (source/'.env').write_text('MEETMIND_DATABASE_URL=sqlite+aiosqlite:///./data/meeting.db\nMEETMIND_CONFIG_PATH=config/config.local.yaml\n')
    (source/'data').mkdir()
    (source/'data/meeting.db').write_bytes(b'fixture database bytes')
    migration = loader(tmp_path)
    assert migration.migrate(apply=True) == 2
    assert (tmp_path/'.local/api/meeting.db').read_bytes() == b'fixture database bytes'
    text = (tmp_path/'infra/config/env/api/api.env').read_text()
    assert 'sqlite+aiosqlite:///./.local/api/meeting.db' in text
    assert 'infra/config/api/local.yaml' in text
    assert migration.migrate(apply=True) == 0


def test_any_conflict_stops_before_moving_any_state(tmp_path):
    source=tmp_path/'backend'
    source.mkdir()
    (source/'.env').write_text('legacy')
    (source/'data').mkdir()
    target=tmp_path/'infra/config/env/api'
    target.mkdir(parents=True)
    (target/'api.env').write_text('current')
    migration=loader(tmp_path)
    with pytest.raises(RuntimeError, match='destinations already exist'):
        migration.migrate(apply=True)
    assert (source/'.env').read_text() == 'legacy'
    assert (source/'data').exists()
    assert (target/'api.env').read_text() == 'current'
