from dataclasses import replace
import asyncio
import pytest
from botmenagerie.providers import Reply, Message
from botmenagerie.runtime import Runtime, History, Quota, QuotaError, BusyError, RequestError


class FakeProvider:
    name = "fake"
    from botmenagerie.providers import Capabilities
    capabilities = Capabilities()
    def __init__(self):
        self.calls = []
        self.wait = None
    async def complete(self, system, history, question, *, json_output=False):
        self.calls.append((system, list(history), question, json_output))
        if self.wait:
            await self.wait.wait()
        return Reply(f"answer {question}")
    async def close(self):
        pass


def test_isolation_and_reset():
    h = History()
    key = (1, 2, 3, False)
    h.add(key, "secret", "answer")
    assert h.get(key)[0].content == "secret"
    for other in [(1, 2, 4, False), (1, 2, 3, True), (1, 3, 3, False), (2, 2, 3, False)]:
        assert h.get(other) == []
    h.reset(1, 2, 3)
    assert h.get(key) == []


def test_history_bounds_and_expiry():
    h = History(turns=2, ttl=0, max_chars=100)
    h.add((1,2,3,False), "q", "answer")
    assert h.get((1,2,3,False)) == []
    h = History(turns=2, ttl=500, max_chars=25)
    key = (1,2,3,False)
    for n in range(6): h.add(key, str(n), str(n))
    assert len(h.get(key)) == 4


def test_quota_and_day_boundary(tmp_path):
    q = Quota(tmp_path / "data" / "usage.sqlite3")
    assert q.reserve(1, 1, 2)
    assert not q.reserve(1, 1, 2)
    assert q.reserve(2, 1, 2)
    assert not q.reserve(3, 1, 2)
    assert q.counts(2) == (1, 2)
    q.close()
    assert (tmp_path / "data" / "usage.sqlite3").is_file()


def test_authorized_default_owner_only(config):
    p = FakeProvider()
    r = Runtime(config, p, quota=Quota(":memory:"))
    assert r.authorized(101,202,303,set())
    assert not r.authorized(101,202,404,set())
    assert not r.authorized(101,203,303,set())
    r.cfg = replace(config, allow_members=True, allowed_role_id=77)
    assert r.authorized(101,202,404,{77})
    assert not r.authorized(101,202,404,{88})


@pytest.mark.asyncio
async def test_runtime_isolated_conversations(config):
    cfg = replace(config, cooldown_seconds=0)
    p = FakeProvider()
    r = Runtime(cfg, p, quota=Quota(":memory:"))
    kw = dict(guild_id=101, channel_id=202, user_id=303, question="first", private=False)
    await r.ask(**kw)
    await r.ask(**(kw | {"private": True, "question": "private"}))
    assert not p.calls[1][1]
    await r.ask(**(kw | {"question": "next"}))
    assert p.calls[2][1][0].content == "first"
    await r.close()


@pytest.mark.asyncio
async def test_quota_enforced(config):
    cfg = replace(config, cooldown_seconds=0, user_daily_limit=1)
    r = Runtime(cfg, FakeProvider(), quota=Quota(":memory:"))
    await r.ask(guild_id=101, channel_id=202, user_id=303, question="one", private=False)
    with pytest.raises(QuotaError):
        await r.ask(guild_id=101, channel_id=202, user_id=303, question="two", private=False)
    await r.close()


@pytest.mark.asyncio
async def test_invalid_question_not_counted(config):
    r = Runtime(config, FakeProvider(), quota=Quota(":memory:"))
    with pytest.raises(RequestError):
        await r.ask(guild_id=101, channel_id=202, user_id=303, question="", private=False)
    assert r.quota.counts(303) == (0,0)
    await r.close()


@pytest.mark.asyncio
async def test_busy_request_does_not_duplicate(config):
    cfg = replace(config, cooldown_seconds=0)
    p = FakeProvider()
    p.wait = asyncio.Event()
    r = Runtime(cfg, p, quota=Quota(":memory:"))
    args = dict(guild_id=101, channel_id=202, user_id=303, question="one", private=False)
    first = asyncio.create_task(r.ask(**args))
    await asyncio.sleep(0)
    with pytest.raises(BusyError):
        await r.ask(**(args | {"question": "duplicate"}))
    p.wait.set()
    await first
    assert len(p.calls) == 1
    await r.close()

@pytest.mark.asyncio
async def test_runtime_defense_in_depth_denies_other_guild(config):
    from botmenagerie.runtime import AccessError
    r = Runtime(config, FakeProvider(), quota=Quota(":memory:"))
    with pytest.raises(AccessError):
        await r.ask(guild_id=999, channel_id=202, user_id=303, private=False, question="test")
    with pytest.raises(AccessError):
        await r.ask(guild_id=101, channel_id=202, user_id=404, private=False, question="test")
    assert r.quota.counts(404) == (0,0)
    await r.close()
