from __future__ import annotations

import asyncio
from types import SimpleNamespace

import jwt
import pytest
from starlette.testclient import TestClient

from meetmind.app.main import create_app
from meetmind.app.settings import Settings, load_config
from meetmind.modules.live.models.transcript import Segment
from meetmind.modules.meeting.models.platform import detect_platform, livekit_link
from meetmind.integrations.bot import livekit_bot_client as livekit_bot
from meetmind.integrations.bot.livekit_bot_client import LiveKitBot
from meetmind.integrations.meet.livekit_room_client import LiveKitRooms
from tests.conftest import Session

SECRET = "livekit-secret-livekit-secret-1234567890"


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        data_dir=tmp_path / "data",
        jwt_secret="test-secret-test-secret-test-secret-123",
        config_path=tmp_path / "missing.yaml",
        livekit_url="wss://example.livekit.cloud",
        livekit_api_key="key",
        livekit_api_secret=SECRET,
    )
    config = load_config(settings.config_path)
    config["bot"] = {"adapter": "fake", "speed": 5000.0}
    with TestClient(create_app(settings, config)) as c:
        yield c


def create_meeting(client, owner, platform: str, meet_url: str | None = None):
    org = client.post("/api/orgs", json={"name": "Nhóm"}, headers=owner.headers).json()["id"]
    body = {"org_id": org, "title": "Họp", "platform": platform, "meet_url": meet_url}
    return client.post("/api/meetings", json=body, headers=owner.headers)


def test_only_participants_get_a_pass_and_only_for_their_room(client):
    owner, stranger = Session(client, "a@x.vn", "Lan"), Session(client, "b@x.vn", "Đức")
    assert client.get("/api/config").json()["livekit"] is True
    meeting = create_meeting(client, owner, "livekit").json()
    path = f"/api/meetings/{meeting['id']}/video-token"

    assert client.post(path, headers=stranger.headers).status_code in (403, 404)
    issued = client.post(path, headers=owner.headers).json()
    assert issued["url"] == "wss://example.livekit.cloud"
    claims = jwt.decode(issued["token"], SECRET, algorithms=["HS256"])
    assert claims["sub"] == owner.user_id and claims["name"] == "Lan"
    assert claims["video"]["room"] == f"meetmind-{meeting['id']}"
    assert not claims["video"].get("roomAdmin") and claims["exp"] - claims["nbf"] <= 600


def test_a_livekit_meeting_needs_no_link_and_runs_like_any_other(client):
    owner = Session(client, "a@x.vn", "Lan")
    refused = create_meeting(client, owner, "livekit", "https://meet.google.com/abc-defg-hij")
    assert refused.status_code == 400
    meeting = create_meeting(client, owner, "livekit").json()
    assert meeting["platform"] == "livekit" and meeting["meet_url"] is None

    assert client.post(f"/api/meetings/{meeting['id']}/start", headers=owner.headers).status_code == 202
    for _ in range(200):
        status = client.get(f"/api/meetings/{meeting['id']}", headers=owner.headers).json()["meeting"]["status"]
        if status == "ready":
            break
        client.portal.call(asyncio.sleep, 0.02)
    assert status == "ready"
    over = client.post(f"/api/meetings/{meeting['id']}/video-token", headers=owner.headers)
    assert over.status_code == 400 and "kết thúc" in over.json()["detail"]


def test_no_pass_for_a_meeting_on_another_platform(client):
    owner = Session(client, "a@x.vn", "Lan")
    meeting = create_meeting(client, owner, "zoom").json()
    assert client.post(f"/api/meetings/{meeting['id']}/video-token", headers=owner.headers).status_code == 400


def test_room_modes_are_kept_for_livekit_and_an_audio_only_pass_has_no_camera(client):
    owner = Session(client, "a@x.vn", "Lan")
    org = client.post("/api/orgs", json={"name": "Nhóm"}, headers=owner.headers).json()["id"]
    body = {"org_id": org, "title": "Họp", "audio_only": True, "push_to_talk": True}

    def create(platform):
        return client.post("/api/meetings", json={**body, "platform": platform}, headers=owner.headers).json()

    meeting = create("livekit")
    assert meeting["audio_only"] and meeting["push_to_talk"]
    issued = client.post(f"/api/meetings/{meeting['id']}/video-token", headers=owner.headers).json()
    sources = jwt.decode(issued["token"], SECRET, algorithms=["HS256"])["video"]["canPublishSources"]
    assert "microphone" in sources and "camera" not in sources
    other = create("zoom")
    assert not other["audio_only"] and not other["push_to_talk"]


def test_livekit_link_is_recognised():
    assert detect_platform(livekit_link("m1")) == "livekit"


class FakeRoom:
    def __init__(self):
        self.remote_participants = {}

    def on(self, _event):
        return lambda handler: handler

    async def connect(self, url, token, options):
        self.token = token
        assert options.auto_subscribe is False

    async def disconnect(self): ...


class FakeTranscript:
    def __init__(self, fails: bool = False):
        self.fails = fails
        self.finished = self.closed = False

    async def read(self, meeting_id):
        if self.fails:
            raise RuntimeError("Whisper is down")
        if not self.finished:
            return [], False
        return [Segment(id="s", meeting_id=meeting_id, speaker="Lan", start_ms=0, end_ms=1, text="Câu cuối")], True

    async def finish(self):
        self.finished = True

    async def close(self):
        self.closed = True


def make_bot(monkeypatch, transcript, **options):
    monkeypatch.setattr(livekit_bot.rtc, "Room", FakeRoom)
    rooms = LiveKitRooms("wss://x", "key", SECRET)
    closed: list[str] = []

    async def close(room):
        closed.append(room)

    async def open_transcript():
        return transcript

    monkeypatch.setattr(rooms, "close", close)
    return LiveKitBot(rooms, SimpleNamespace(open=open_transcript), **options), closed


async def test_bot_listens_hidden_and_keeps_the_last_sentence_when_the_meeting_ends(monkeypatch):
    transcript = FakeTranscript()
    bot, closed = make_bot(monkeypatch, transcript)
    await bot.join("m", livekit_link("m"))
    grants = jwt.decode(bot._runs["m"].room.token, SECRET, algorithms=["HS256"])["video"]
    assert grants["hidden"] and not grants["canPublish"]
    segments, events = bot.segments("m"), bot.events("m")
    await bot.leave("m")
    assert [s.text async for s in segments] == ["Câu cuối"]
    assert [e.type async for e in events] == ["joined", "ended"]
    assert closed == ["meetmind-m"] and transcript.closed


async def test_bot_leaves_an_empty_room(monkeypatch):
    bot, closed = make_bot(monkeypatch, FakeTranscript(), empty_timeout_s=0)
    await bot.join("m", livekit_link("m"))
    assert [e.type async for e in bot.events("m")] == ["joined", "ended"]
    assert closed == ["meetmind-m"]


async def test_people_stay_in_the_room_when_only_the_transcript_fails(monkeypatch):
    transcript = FakeTranscript(fails=True)
    bot, closed = make_bot(monkeypatch, transcript)
    await bot.join("m", livekit_link("m"))
    assert [e.type async for e in bot.events("m")] == ["joined", "failed"]
    assert closed == [] and transcript.closed
