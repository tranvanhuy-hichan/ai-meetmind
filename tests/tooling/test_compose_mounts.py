"""Guard against YAML flow lists splitting comma-separated tmpfs options."""
from pathlib import Path

import yaml


def test_every_tmpfs_entry_is_an_absolute_mount():
    root = Path(__file__).resolve().parents[2]
    config = yaml.safe_load((root / 'compose.yaml').read_text())
    for name, service in config['services'].items():
        for mount in service.get('tmpfs', []):
            assert isinstance(mount, str) and mount.startswith('/'), (name, mount)
