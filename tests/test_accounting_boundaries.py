"""A Discord conversation, an admitted question and a provider call have different scopes."""
import csv
import io
import sys
from dataclasses import replace
from datetime import datetime, timezone
from functools import partial
from types import SimpleNamespace as NS

import httpx
import pytest

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.config import GuildRoute
from botmenagerie.discord_bot import build_client
from botmenagerie.providers import create_provider
from botmenagerie.runtime import History, Quota, Runtime
from link_fixtures import USER
from test_parity import FakeProvider, Message, fake_discord
from test_search_modes import service
from test_threads import Thread, interaction, threaded


async def test_actual_public_message_slash_scope_and_reset(config, monkeypatch):
    fake_discord(monkeypatch)
    monkeypatch.setattr(sys.modules['discord'], 'Thread', Thread, raising=False)
    cfg = replace(config, allow_members=True, cooldown_seconds=0, public_default=False,
                  user_daily_limit=0, group_daily_limit=0, additional_guilds=(GuildRoute(404, 505, True),))
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    bot = build_client(cfg, rt)
    commands = bot.tree.group.commands
    try:
        parent = Message()
        await bot.on_message(parent)
        await commands['ask'](interaction(parent), 'public follow-up', public=True)
        assert rt.provider.calls[-1][1][0].content == 'hello'
        await commands['ask'](interaction(parent), 'private')
        assert rt.provider.calls[-1][1] == []
        await bot.on_message(Message(content='<@999> public again'))
        assert [v.content for v in rt.provider.calls[-1][1][::2]] == ['hello', 'public follow-up']
        for other in (Message(uid=707), Message(gid=404, cid=505), threaded(), threaded(cid=902)):
            await bot.on_message(other)
            assert rt.provider.calls[-1][1] == []
        await commands['ask'](interaction(threaded()), 'thread private', public=False)
        assert rt.provider.calls[-1][1] == []
        await commands['reset'](interaction(threaded()))
        assert set(rt.history.items) == {(101, 202, 303, False), (101, 202, 303, True),
                                         (101, 202, 707, False), (404, 505, 303, False),
                                         (101, 902, 303, False)}
        assert rt.quota.counts(303) == (8, 9)
        owner = interaction(parent)
        await commands['usage'](owner)
        assert owner.response.send_message.await_args.args[0].count('unlimited') == 2
        member = interaction(Message(uid=707))
        await commands['usage'](member)
        assert 'across this bot' not in member.response.send_message.await_args.args[0]
    finally:
        await bot.close()


@pytest.mark.parametrize('zone', ['Asia/Taipei', 'UTC'])
async def test_midnights_and_sqlite_reopen(config, monkeypatch, zone):
    # Taipei midnight is 16:00 UTC. Run two different boundaries on a fixed clock.
    now = datetime(2026, 1, 1, 15, 59, 59, tzinfo=timezone.utc)

    class Clock:
        @classmethod
        def now(cls, tz):
            return now.astimezone(tz)

    monkeypatch.setattr(runtime, 'datetime', Clock)
    monkeypatch.setattr(runtime, 'Ledger', partial(runtime.Ledger, clock=lambda: now))
    cfg = replace(config, cooldown_seconds=0, timezone_name=zone, user_daily_limit=0, group_daily_limit=0)
    rt = Runtime(cfg, FakeProvider())
    try:
        await rt.ask(**USER, question='first')
        now = datetime(2026, 1, 1, 16, tzinfo=timezone.utc)
        expected = 0 if zone == 'Asia/Taipei' else 1
        assert rt.quota.counts(303) == (expected, expected)
        await rt.ask(**USER, question='second')
        assert rt.usage_meter.report(1)['questions'] == 2
        now = datetime(2026, 1, 2, 0, tzinfo=timezone.utc)
        expected = 1 if zone == 'Asia/Taipei' else 0
        assert rt.quota.counts(303) == (expected, expected)
        assert rt.usage_meter.report(1)['questions'] == 0
        await rt.ask(**USER, question='third')
        assert rt.history.items
    finally:
        await rt.close()

    rt = Runtime(cfg, FakeProvider())
    try:
        assert not rt.history.items
        assert rt.quota.counts(303) == (expected + 1, expected + 1)
        assert [rt.usage_meter.report(n)['questions'] for n in (1, 7, 30)] == [1, 3, 3]
    finally:
        await rt.close()


def test_memory_trims_pairs_then_expires(monkeypatch):
    clock = NS(value=10)
    monkeypatch.setattr(runtime, 'time', NS(monotonic=lambda: clock.value))
    h = History(turns=3, ttl=10, max_chars=10)
    key = (101, 202, 303, False)
    for q in ('a', 'b', 'c', 'd'):
        h.add(key, q, '-')
    assert [m.content for m in h.get(key)[::2]] == ['b', 'c', 'd']
    h.add(key, 'longer', 'yes')
    assert [m.content for m in h.get(key)] == ['longer', 'yes']
    clock.value = 19
    assert h.get(key)
    clock.value = 20
    assert not h.get(key)


@pytest.mark.parametrize('enabled', [True, False])
async def test_history_attachment_and_quote_boundaries(config_factory, enabled):
    rt, calls = service(config_factory, history_enabled=enabled, cooldown_seconds=0)
    try:
        key = (101, 202, 303, False)
        if enabled:
            rt.history.add(key, 'old-question', 'old-answer')
        before = rt.history.get(key)
        await rt.ask(**USER, question='compare', quoted_context='{"author":"self","text":"quoted-example"}',
                     files=(InputFile('a.txt', b'local-text'), InputFile('b.png', b'\x89PNG\r\n\x1a\nremote-bytes')))
        assert [name for name, _ in calls] == ['assets', 'chat-with-ai']
        prompt = calls[-1][1]['promptObject']['prompt']
        assert all(part in prompt for part in ('compare', 'a.txt', 'local-text', 'quoted-example'))
        assert all(part not in prompt for part in ('old-question', 'old-answer', 'remote-bytes'))
        assert rt.history.get(key) == before
        assert rt.quota.counts(303) == (1, 1)
    finally:
        await rt.close()


async def test_csv_zero_and_absence_survive_restart(config):
    cfg = replace(config, cooldown_seconds=0)
    response = dict(choices=[dict(finish_reason='stop', message=dict(content='synthetic-answer'))],
                    usage=dict(prompt_tokens=0, total_tokens=0))
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=response)))
    rt = Runtime(cfg, create_provider(cfg, client=client))
    try:
        await rt.ask(**USER, question='synthetic-input')
    finally:
        await rt.close()
    rt = Runtime(cfg, FakeProvider())
    try:
        report = await rt.usage_meter.report_async(7, True)
        assert report['calls'] == report['questions'] == 1
        value = report['csv'].decode('utf-8-sig')
        rows = list(csv.DictReader(io.StringIO(value)))
        api = next(row for row in rows if row['record_type'] == 'api_daily')
        assert (api['input_tokens_n'], api['input_tokens_sum']) == ('1', '0')
        assert (api['output_tokens_n'], api['output_tokens_sum']) == ('0', '')
        assert not {'uid', 'user_id', 'request_id', 'channel_id', 'guild_id'}.intersection(api)
        assert all(text not in value for text in ('synthetic-input', 'synthetic-answer', 'fake-test-token'))
        assert not rt.history.items
        for invalid in (True, 1.0, 0, 2, 31):
            with pytest.raises(ValueError):
                rt.usage_meter.report(invalid)
    finally:
        await rt.close()
