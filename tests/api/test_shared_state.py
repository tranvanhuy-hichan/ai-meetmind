from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from fakeredis import FakeAsyncRedis, FakeServer

from meetmind.modules.live.services.pipeline import LivePipeline
from meetmind.modules.room.services.presence import PresenceRegistry
from meetmind.modules.meeting.services.recovery import RecoveryService
from meetmind.common.topics import meeting_topic
from meetmind.common.errors import Invalid
from meetmind.modules.room.models.room import Connection, PresenterState
from meetmind.modules.meeting.models.meeting import Meeting
from meetmind.modules.live.models.transcript import MeetingEvent
from meetmind.integrations.bus.redis_bus_client import RedisBus
from meetmind.integrations.state.redis_state_client import RedisHandStore, RedisMeetingLeases, RedisPresenceStore, RedisPresenterStore


@pytest.fixture
def server():
    return FakeServer()


def connect(server: FakeServer) -> FakeAsyncRedis:
    return FakeAsyncRedis(server=server, decode_responses=True)


class Repo:
    def __init__(self, status: str = "created"):
        self.status = status

    async def set_status(self, meeting_id, status):
        self.status = status

    async def set_started_at(self, meeting_id, started_at):
        pass

    async def set_ended_at(self, meeting_id, ended_at):
        pass

    async def end_meeting(self, meeting_id, ended_at):
        self.status = "ended"

    async def get_meeting(self, meeting_id):
        return Meeting(id=meeting_id, org_id="o", title="t", owner_id="u", invite_code="X", status=self.status)

    async def list_meetings_by_status(self, statuses):
        meeting = await self.get_meeting("m")
        return [meeting] if meeting.status in statuses else []


class Bot:
    def __init__(self):
        self.left = asyncio.Event()

    async def join(self, meeting_id, meet_url): ...

    async def leave(self, meeting_id):
        self.left.set()

    async def segments(self, meeting_id):
        await self.left.wait()
        return
        yield

    async def events(self, meeting_id):
        yield MeetingEvent("joined")
        await self.left.wait()
        yield MeetingEvent("ended")


async def make_process(server, name: str, repo: Repo):
    redis = connect(server)
    bus = RedisBus(redis)
    await bus.start()
    leases = RedisMeetingLeases(redis, name)
    bot = Bot()
    pipeline = LivePipeline(bot, repo, repo, bus, PresenceRegistry(RedisPresenceStore(redis)), None, leases)
    pipeline.open()
    return pipeline, bot, bus, leases


async def until(condition, timeout: float = 2) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


async def test_events_reach_the_readers_of_another_process(server):
    first, second = RedisBus(connect(server)), RedisBus(connect(server))
    await first.start()
    await second.start()
    here, there = first.subscribe(meeting_topic("m")), second.subscribe(meeting_topic("m"))
    elsewhere = second.subscribe(meeting_topic("other"))
    at = datetime(2026, 12, 29, tzinfo=timezone.utc)

    await first.publish(meeting_topic("m"), {"type": "doc.added", "created_at": at})

    expected = {"type": "doc.added", "created_at": at.isoformat()}
    assert await asyncio.wait_for(here.get(), 1) == expected
    assert await asyncio.wait_for(there.get(), 1) == expected
    assert here.queue.empty() and elsewhere.queue.empty()
    await first.close()
    await second.close()


async def test_the_owner_stops_its_bot_when_another_process_is_asked_to(server):
    repo = Repo()
    first, bot, first_bus, leases = await make_process(server, "api-1", repo)
    second, other_bot, second_bus, _ = await make_process(server, "api-2", repo)
    await first.start("m", "https://meet.google.com/x")
    await until(lambda: repo.status == "live")

    with pytest.raises(Invalid, match="đã được gọi"):
        await second.start("m", "https://meet.google.com/x")
    await second.stop("m")

    await until(lambda: repo.status == "ended")
    assert bot.left.is_set() and not other_bot.left.is_set()
    await until(lambda: not first.is_running("m"))
    assert not await leases.is_held("m")
    with pytest.raises(Invalid, match="chưa ở trong"):
        await second.stop("m")
    for part in (first, second):
        await part.shutdown()
    for bus in (first_bus, second_bus):
        await bus.close()


async def test_only_meetings_without_a_living_owner_are_closed(server):
    repo = Repo("live")
    owner, other = RedisMeetingLeases(connect(server), "api-1"), RedisMeetingLeases(connect(server), "api-2")
    finalized: list[str] = []

    async def finalize(meeting_id: str) -> None:
        finalized.append(meeting_id)

    recovery = RecoveryService(repo, other, finalize)
    assert await owner.acquire("m")
    assert await recovery.close_abandoned_meetings() == []    # api-1 is alive and listening
    assert repo.status == "live"

    await owner.release("m")    # what the expiry does when api-1 is killed
    assert await recovery.close_abandoned_meetings() == ["m"]
    assert repo.status == "ended" and finalized == ["m"]


async def test_a_lease_expires_and_belongs_to_one_process_only(server):
    first = RedisMeetingLeases(connect(server), "api-1", ttl_ms=60)
    second = RedisMeetingLeases(connect(server), "api-2", ttl_ms=5000)
    assert await first.acquire("m") and not await second.acquire("m")
    await second.release("m")        # not its lease
    assert await first.is_held("m") and await first.renew("m")
    await asyncio.sleep(0.1)
    assert not await second.is_held("m")
    assert await first.renew("m")    # nobody took it: the owner simply goes on
    await asyncio.sleep(0.1)
    assert await second.acquire("m") and not await first.renew("m")


async def test_presence_is_shared_and_forgets_a_process_that_died(server):
    now = 1000.0
    first = RedisPresenceStore(connect(server), ttl_s=60, clock=lambda: now)
    second = PresenceRegistry(RedisPresenceStore(connect(server), ttl_s=60, clock=lambda: now))
    lan = Connection("c1", "m", "u1", "Lan", "en")
    duc = Connection("c2", "m", "u2", "Đức")
    await first.save(lan)
    await first.save(duc)
    assert await second.online("m") == [{"user_id": "u1", "name": "Lan"}, {"user_id": "u2", "name": "Đức"}]
    assert await second.languages("m") == {"en"}

    now += 50
    await first.save(duc)    # only this connection is still confirmed
    now += 30
    assert await second.online("m") == [{"user_id": "u2", "name": "Đức"}]


async def test_only_one_member_becomes_presenter_and_only_the_presenter_moves(server):
    first, second = RedisPresenterStore(connect(server)), RedisPresenterStore(connect(server))
    results = await asyncio.gather(
        first.put_if_absent("m", PresenterState("u1", "Lan")), second.put_if_absent("m", PresenterState("u2", "Đức"))
    )
    assert sorted(results) == [False, True]
    winner = (await first.get("m")).user_id
    loser = "u2" if winner == "u1" else "u1"
    assert await second.move("m", winner, {"page": 2}) == 1
    assert await second.move("m", loser, {"page": 9}) is None
    state = await first.get("m")
    assert state.position == {"page": 2} and state.seq == 1
    assert await first.delete("m") and not await second.delete("m")
    assert await first.move("m", winner, {"page": 3}) is None


def test_raised_hands_are_one_queue_for_every_process(server):
    async def scenario():
        clock = iter([1.0, 2.0, 3.0]).__next__
        here, there = RedisHandStore(connect(server), clock), RedisHandStore(connect(server), clock)
        await there.add("m", "lan", "Lan")
        await here.add("m", "duc", "Đức")
        await here.add("m", "lan", "Lan")    # keeps the first time
        assert [hand.user_id for hand in await here.list("m")] == ["lan", "duc"]
        await there.remove("m", "lan")
        assert [hand.name for hand in await here.list("m")] == ["Đức"]
        await here.clear("m")
        assert await there.list("m") == []

    asyncio.run(scenario())
