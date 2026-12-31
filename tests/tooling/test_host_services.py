import importlib.util
from pathlib import Path

import pytest


def helper():
    path=Path(__file__).resolve().parents[2]/'infra/scripts/host_services.py'
    spec=importlib.util.spec_from_file_location('host_services',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_running_dependency_is_not_started_again():
    module=helper()
    starts=[]
    module.ensure('dependency', lambda: True, lambda: starts.append('start'))
    assert starts == []


def test_stopped_dependency_is_started_and_waited_for():
    module=helper()
    started=[]
    module.ensure('dependency', lambda: bool(started), lambda: started.append('start'))
    assert started == ['start']


def test_startup_fails_if_dependency_never_becomes_ready():
    module=helper()
    started=[]
    with pytest.raises(SystemExit,match='chưa sẵn sàng'):
        module.ensure('dependency', lambda: False, lambda: started.append('start'),timeout=0)
    assert started == ['start']
