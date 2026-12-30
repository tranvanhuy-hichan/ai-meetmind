"""Workers on other machines are found, used and forgotten without a restart."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import httpx
import pytest
from fakeredis import FakeAsyncRedis
from starlette.testclient import TestClient

from meetmind.app.main import create_app
from meetmind.app.settings import Settings, load_config
from meetmind.common.errors import Invalid
from meetmind.modules.live.models.worker import Worker, WorkerKind, parse_worker
from meetmind.integrations.gateway_client import GatewayWorkers
from meetmind.integrations.speech.transcription_pool_client import TranscriptionPool, TranscriptionServer
from meetmind.integrations.state.memory_state_client import MemoryWorkerRegistry
from meetmind.integrations.state.redis_state_client import RedisWorkerRegistry

LOCAL = TranscriptionServer("local", "http://local:8178", "ws://attendee-view:8178")


def test_only_plain_private_addresses_are_accepted():
    assert parse_worker("gpu-1", "192.168.1.20:8178") == Worker("gpu-1", "192.168.1.20:8178")
    assert parse_worker("vpn", "100.64.0.5:8001").address == "100.64.0.5:8001"  # Tailscale
    refused = ["8.8.8.8:80", "169.254.169.254:80", "0.0.0.0:80", "worker:80", "10.0.0.1", "10.0.0.1:0", "10.0.0.1:80; }", "10.0.0.1:80\n"]
    for address in refused:
        with pytest.raises(Invalid):
            parse_worker("w", address)
    with pytest.raises(Invalid):
        parse_worker("bad name;", "10.0.0.1:80")


async def test_registry_in_redis_forgets_a_silent_worker():
    redis = FakeAsyncRedis(decode_responses=True)
    registry = RedisWorkerRegistry(redis, ttl_ms=500)
    api, speech = Worker("a", "10.0.0.2:8001"), Worker("s", "10.0.0.2:8178")
    await registry.announce(WorkerKind.API, api)
    await registry.announce(WorkerKind.TRANSCRIPTION, speech)
    assert await registry.alive(WorkerKind.API) == [api]
    await registry.withdraw(WorkerKind.TRANSCRIPTION, speech)
    assert await registry.alive(WorkerKind.TRANSCRIPTION) == []
    await asyncio.sleep(0.6)
    assert await registry.alive(WorkerKind.API) == []


async def test_gateway_lists_answering_workers_and_forgives_one_slow_answer(tmp_path):
    registry, up = MemoryWorkerRegistry(), {"10.0.0.2": "one", "10.0.0.3": "somebody-else"}

    def answer(request):
        name = up.get(request.url.host)
        if name is None:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json={"ok": True, "node": name, "shared_state": True})

    one = Worker("one", "10.0.0.2:8001")
    await registry.announce(WorkerKind.API, one)
    await registry.announce(WorkerKind.API, Worker("two", "10.0.0.3:8001"))  # another program answers there
    path = tmp_path / "workers.conf"
    gateway = GatewayWorkers(registry, path, httpx.AsyncClient(transport=httpx.MockTransport(answer)))
    await gateway.refresh()
    assert path.read_text() == "server 10.0.0.2:8001 max_fails=1 fail_timeout=5s;\n"
    up.clear()
    await gateway.refresh()
    await gateway.refresh()
    assert "10.0.0.2" in path.read_text()
    await gateway.refresh()
    assert path.read_text() == ""
    up["10.0.0.2"] = "one"
    await gateway.refresh()
    await registry.withdraw(WorkerKind.API, one)
    await gateway.refresh()
    assert path.read_text() == ""


def make_pool(loads: dict[str, dict | None], registry) -> tuple[TranscriptionPool, list[str]]:
    opened = []

    def answer(request):
        load = loads.get(request.url.host)
        if load is None:
            raise httpx.ConnectError("down")
        if request.url.path == "/health":
            return httpx.Response(200, json={"engine": "faster-whisper", "streaming": True, **load})
        assert request.headers["authorization"] == "Bearer key"
        opened.append(request.url.host)
        return httpx.Response(200, json={"id": "s1", "token": "t/1"})

    return TranscriptionPool(LOCAL, "key", registry, httpx.MockTransport(answer)), opened


async def test_a_meeting_goes_to_the_least_busy_worker_and_to_this_machine_without_one():
    registry = MemoryWorkerRegistry()
    for number in (2, 3, 4):
        await registry.announce(WorkerKind.TRANSCRIPTION, Worker(f"w{number}", f"10.0.0.{number}:8178"))
    free = {"sessions": 1, "max_sessions": 16}
    loads = {"local": free, "10.0.0.2": {"sessions": 4, "max_sessions": 16}, "10.0.0.3": {"sessions": 1, "max_sessions": 8}}
    pool, opened = make_pool(loads, registry)

    session = await pool.open("vi")
    assert session.server.name == "w3"
    assert session.socket_url(session.server.audio_url) == "ws://10.0.0.3:8178/v1/realtime/audio/s1?token=t%2F1"

    loads["10.0.0.3"] = {"sessions": 8, "max_sessions": 8}  # full
    assert (await pool.open()).server.name == "w2"
    del loads["10.0.0.2"]
    assert (await pool.open()).server == LOCAL
    assert opened == ["10.0.0.3", "10.0.0.2", "local"]
    loads.clear()
    with pytest.raises(RuntimeError, match="chưa sẵn sàng"):
        await pool.open()


async def test_transcription_goes_on_here_when_the_registry_is_down():
    class Broken:
        async def alive(self, kind):
            raise ConnectionError("redis is down")

    pool, _ = make_pool({"local": {"sessions": 0, "max_sessions": 16}}, Broken())
    assert (await pool.open()).server == LOCAL


def test_worker_route_needs_the_key_and_a_reachable_worker(tmp_path):
    settings = Settings(_env_file=None, database_url=f"sqlite+aiosqlite:///{tmp_path / 't.db'}", data_dir=tmp_path,
                        jwt_secret="test-secret-test-secret-test-secret-123", config_path=tmp_path / "missing.yaml")
    config = load_config(settings.config_path)
    config["bot"] = {"adapter": "fake", "whisper_api_key": "key"}
    body = {"name": "gpu-1", "address": "10.0.0.2:8178"}
    path, auth = "/api/workers/transcription", {"Authorization": "Bearer key"}
    with TestClient(create_app(settings, config)) as client:
        assert client.post(path, json=body).status_code == 401
        assert client.post(path, json=body, headers={"Authorization": "Bearer khóa sai".encode()}).status_code == 401
        container = client.app.state.container
        container.transcription, _ = make_pool({}, None)
        assert client.post(path, json=body, headers=auth).json() == {"reachable": False}
        container.transcription, _ = make_pool({"10.0.0.2": {"sessions": 0, "max_sessions": 16}}, None)
        assert client.post(path, json=body, headers=auth).json() == {"reachable": True}
        alive = lambda: client.portal.call(container.shared.workers.alive, WorkerKind.TRANSCRIPTION)
        assert alive() == [Worker("gpu-1", "10.0.0.2:8178")]
        assert client.post(path + "/leave", json=body, headers=auth).status_code == 204
        assert alive() == []
        assert client.post(path, json={**body, "address": "8.8.8.8:80"}, headers=auth).status_code == 400


def test_without_a_key_nobody_can_announce_a_worker(client, monkeypatch):
    monkeypatch.delenv("WHISPER_API_KEY", raising=False)
    body = {"name": "x", "address": "10.0.0.2:8178"}
    response = client.post("/api/workers/transcription", json=body, headers={"Authorization": "Bearer "})
    assert response.status_code == 401


def test_attendee_may_send_audio_to_private_addresses_only(monkeypatch):
    script = Path(__file__).resolve().parents[2] / "scripts/attendee/patch_whisper.py"
    spec = importlib.util.spec_from_file_location("patch_whisper", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = 'import os\ndef check(audio_url):\n            if True:\n                if audio_url:\n                    if not audio_url.lower().startswith("wss://"):\n                        raise ValueError(audio_url)\n'
    older = source.replace(
        '                    if not audio_url.lower().startswith("wss://"):',
        "                    # MeetMind: permit plaintext only on the local Docker/loopback transport.\n                    local_socket = False\n"
        '                    if not audio_url.lower().startswith("wss://") and not local_socket:',
    )
    patched = module.patch_local_socket(source)
    assert module.patch_local_socket(patched) == patched == module.patch_local_socket(older)
    names: dict = {}
    exec(patched, names)
    monkeypatch.setenv("MEETMIND_LOCAL_WHISPER", "1")
    for url in ("ws://192.168.1.20:8178/x", "ws://host.docker.internal:8178/x", "wss://example.com/x"):
        names["check"](url)
    for url in ("ws://8.8.8.8/x", "ws://example.com/x"):
        with pytest.raises(ValueError):
            names["check"](url)
