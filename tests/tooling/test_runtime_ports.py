import importlib.util
import json
from pathlib import Path
import socket
import sys
from types import SimpleNamespace

import pytest


def test_port_check_rejects_another_process_but_accepts_own_container(monkeypatch):
    path = Path(__file__).resolve().parents[2] / 'infra/scripts/runtime.py'
    spec = importlib.util.spec_from_file_location('runtime_ports', path)
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        config = {'services': {'transcription': {'ports': [{'published': str(port), 'host_ip': '127.0.0.1'}]}}}
        monkeypatch.setattr(runtime, 'configuration', lambda _: config)
        monkeypatch.setattr(sys, 'argv', ['runtime.py', 'check-port', 'transcription', '--', 'docker', 'compose'])
        calls = []
        def unrelated(args, **kwargs):
            calls.append(args)
            return SimpleNamespace(stdout='')
        monkeypatch.setattr(runtime.subprocess, 'run', unrelated)
        with pytest.raises(SystemExit, match=f'Cổng {port}'):
            runtime.main()
        assert all('kill' not in args and 'stop' not in args for args in calls)
        def owned(args, **kwargs):
            if args[1] == 'inspect':
                return SimpleNamespace(stdout=json.dumps([{'State': {'Running': True},
                    'NetworkSettings': {'Ports': {'8178/tcp': [{'HostPort': str(port)}]}}}]))
            return SimpleNamespace(stdout='container1\n')
        monkeypatch.setattr(runtime.subprocess, 'run', owned)
        runtime.main()
