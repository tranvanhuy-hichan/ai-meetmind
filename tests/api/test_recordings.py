from __future__ import annotations

import shutil
import time

import numpy as np
import pytest
from starlette.testclient import TestClient

from meetmind.api.main import create_app
from meetmind.api.settings import Settings, load_config
from meetmind.integrations.audio.audio_mixer import AudioMixer
from tests.conftest import Session

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")


@pytest.fixture
def client(tmp_path):
    """LiveKit set up, and a demo bot that joins quickly and then stays in the meeting."""
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        data_dir=tmp_path / "data",
        jwt_secret="test-secret-test-secret-test-secret-123",
        config_path=tmp_path / "missing.yaml",
        livekit_url="wss://example.livekit.cloud",
        livekit_api_key="key",
        livekit_api_secret="livekit-secret-livekit-secret-1234567890",
    )
    config = load_config(settings.config_path)
    config["bot"] = {"adapter": "fake", "speed": 10.0, "gap_s": 300.0}
    with TestClient(create_app(settings, config)) as c:
        yield c


def samples(value: int, seconds: float) -> bytes:
    return np.full(int(16000 * seconds), value, dtype=np.int16).tobytes()


def test_mixer_adds_voices_keeps_silence_and_never_overflows(tmp_path):
    mixer = AudioMixer(tmp_path / "m.pcm")
    mixer.add("a", samples(1000, 1), at_s=1.0)
    mixer.add("b", samples(500, 1), at_s=1.0)  # speaks at the same time
    mixer.add("a", samples(30000, 1), at_s=4.0)  # came back after two quiet seconds
    mixer.add("b", samples(30000, 1), at_s=4.0)
    mixer.close(at_s=5.0)
    heard = np.fromfile(tmp_path / "m.pcm", dtype=np.int16)
    assert len(heard) == 5 * 16000
    assert heard[8000] == 1500
    assert heard[16000 + 8000] == 0
    assert heard[3 * 16000 + 8000] == 32767
    assert heard[-1] == 0


def test_chunks_of_one_microphone_follow_each_other_despite_late_arrival(tmp_path):
    mixer = AudioMixer(tmp_path / "m.pcm")
    mixer.add("a", samples(7, 0.1), at_s=0.1)
    mixer.add("a", samples(7, 0.1), at_s=0.35)  # arrived late, but is not a pause
    mixer.close(at_s=0.0)
    assert np.fromfile(tmp_path / "m.pcm", dtype=np.int16).tolist() == [7] * 3200


def live_meeting(client) -> tuple[str, dict, dict, dict]:
    people = [("host", "Chủ trì"), ("member", "Thành viên"), ("other", "Người ngoài")]
    host, member, outsider = [Session(client, f"{key}@example.com", name).headers for key, name in people]
    org = client.post("/api/orgs", json={"name": "Nhóm"}, headers=host).json()
    meeting = client.post("/api/meetings", json={"org_id": org["id"], "title": "Họp", "platform": "livekit"}, headers=host)
    assert meeting.status_code == 200, meeting.text
    client.post("/api/meetings/join", json={"invite_code": meeting.json()["invite_code"]}, headers=member)
    return meeting.json()["id"], host, member, outsider


def wait_for(client, meeting_id, headers, condition) -> list[dict]:
    for _ in range(200):
        found = client.get(f"/api/meetings/{meeting_id}/recordings", headers=headers).json()
        if condition(found):
            return found
        time.sleep(0.05)
    raise AssertionError(found)


@needs_ffmpeg
def test_host_records_and_the_meeting_can_listen_afterwards(client):
    meeting_id, host, member, outsider = live_meeting(client)
    path = f"/api/meetings/{meeting_id}/recordings"

    assert client.post(path, headers=host).status_code == 400  # not live yet
    assert client.post(f"/api/meetings/{meeting_id}/start", headers=host).status_code == 202
    for _ in range(200):
        if client.get(f"/api/meetings/{meeting_id}", headers=host).json()["meeting"]["status"] == "live":
            break
        time.sleep(0.05)

    assert client.post(path, headers=member).status_code == 403
    started = client.post(path, headers=host)
    assert started.status_code == 201, started.text
    assert client.post(path, headers=host).status_code == 400  # already recording
    assert client.delete(f"/api/recordings/{started.json()['id']}", headers=host).status_code == 400
    assert client.post(f"{path}/stop", headers=host).status_code == 202

    [ready] = wait_for(client, meeting_id, member, lambda r: r and r[0]["status"] == "ready")
    assert ready["duration_ms"] == 2000 and ready["size"] > 0
    file = client.get(f"/api/recordings/{ready['id']}/file", headers=member)
    assert file.status_code == 200 and file.headers["content-type"] == "audio/mp4"
    assert file.content[4:8] == b"ftyp"

    assert client.get(path, headers=outsider).status_code == 403
    assert client.get(f"/api/recordings/{ready['id']}/file", headers=outsider).status_code == 403
    assert client.delete(f"/api/recordings/{ready['id']}", headers=member).status_code == 403

    # the second one is still running when the meeting ends
    assert client.post(path, headers=host).status_code == 201
    assert client.post(f"/api/meetings/{meeting_id}/end", headers=host).status_code == 202
    both = wait_for(client, meeting_id, host, lambda r: len(r) == 2 and all(x["status"] == "ready" for x in r))

    for recording in both:
        assert client.delete(f"/api/recordings/{recording['id']}", headers=host).status_code == 204
    assert client.get(path, headers=host).json() == []


def test_entering_the_room_starts_the_transcript_without_any_button(client):
    meeting_id, host, member, _ = live_meeting(client)
    status = lambda: client.get(f"/api/meetings/{meeting_id}", headers=host).json()["meeting"]["status"]
    assert status() == "created"
    assert client.post(f"/api/meetings/{meeting_id}/video-token", headers=member).status_code == 200  # not the host
    assert client.post(f"/api/meetings/{meeting_id}/video-token", headers=host).status_code == 200
    for _ in range(200):
        if status() == "live":
            break
        time.sleep(0.05)
    assert status() == "live"
    assert client.post(f"/api/meetings/{meeting_id}/recordings", headers=host).status_code == 201
