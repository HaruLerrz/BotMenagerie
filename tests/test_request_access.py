"""Revoke cached grants at request boundaries. All transports are synthetic."""
import asyncio
import sys
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie import assets
from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import build_client
from botmenagerie.onemin import OneminAdapter
from botmenagerie.providers import Reply, create_provider
from botmenagerie.request_safety import check_access
from botmenagerie.runtime import AccessError, Quota, Runtime
from link_fixtures import USER, answer, direct_answer
from test_access_reply import reference
from test_parity import FakeProvider, Message, call, fake_discord, sse
from test_threads import Thread, interaction, threaded


@pytest.mark.parametrize('change', ['missing', 'replacement', 'role', 'view', 'send', 'bot', 'channel',
                                    'quote', 'archive', 'lock', 'membership', 'late-cache'])
@pytest.mark.parametrize('entry', ['slash', 'message'])
async def test_stop_after_generation_and_recover(config, monkeypatch, change, entry):
    fake_discord(monkeypatch)
    monkeypatch.setattr(sys.modules['discord'], 'Thread', Thread, raising=False)
    cfg = replace(config, cooldown_seconds=0, url_read_enabled=False,
                  allow_members=True, allowed_role_id=505)
    factory = threaded if change in ('archive', 'lock', 'membership') else Message
    m = factory(uid=707, roles=(505,))
    if change == 'membership':
        m.channel.private = True
    if change == 'quote':
        reference(m)
    cache = dict(actor=m.author, channel=m.channel)
    if change == 'late-cache':
        cache['actor'] = None
    m.guild.get_member = lambda uid: cache['actor']
    m.guild.get_channel_or_thread = lambda cid: cache['channel']

    def revoke():
        if change == 'missing':
            cache['actor'] = None
        elif change in ('replacement', 'late-cache'):
            cache['actor'] = NS(id=707, roles=[], bot=False)
        elif change == 'role':
            m.author.roles.clear()
        elif change == 'channel':
            cache['channel'] = None
        elif change == 'membership':
            m.channel.actor_member = False
        elif change in ('archive', 'lock'):
            # A different object in the cache, not a mutation of the event.
            cache['channel'] = Thread(m.guild, archived=change == 'archive', locked=change == 'lock')
        else:
            cache['channel'] = NS(id=202, permissions_for=lambda member: NS(
                view_channel=change != 'view' and not (change == 'bot' and member.id == 999),
                send_messages=change != 'send', read_message_history=change != 'quote'))

    class Revoke(FakeProvider):
        async def complete(self, *args, **kwargs):
            result = await super().complete(*args, **kwargs)
            if len(self.calls) == 1:
                revoke()
            return result

    rt = Runtime(cfg, Revoke(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        if entry == 'slash':
            i = interaction(m)
            await client.tree.group.commands['ask'](i, 'hello')
            if change == 'quote':  # Unquoted questions don't need a history grant.
                i.edit_original_response.assert_awaited_once()
                assert rt.history.items
                return
            i.edit_original_response.assert_not_awaited()
        else:
            await client.on_message(m)
            m.original.edit.assert_not_awaited()
        assert rt.quota.counts(707) == (1, 1) and not rt._active and not rt.history.items
        check_access()
        again = Message(uid=707, roles=(505,))
        await client.on_message(again)
        again.original.edit.assert_awaited_once()
        assert rt.quota.counts(707) == (2, 2)
    finally:
        await client.close()


@pytest.mark.parametrize('stage', ['defer', 'read', 'parse'])
async def test_no_further_files_or_reservation(config, monkeypatch, stage):
    fake_discord(monkeypatch)
    m = Message()
    i = interaction(m)
    allowed = True

    def revoke():
        nonlocal allowed
        allowed = False

    m.guild.get_member = lambda uid: m.author if allowed else None
    first, second = (NS(filename='example.txt', size=2, read=AsyncMock(return_value=b'hi')) for _ in range(2))
    parsed = []
    decode = assets._decode_text

    def record(data):
        parsed.append(data)
        if stage == 'parse':
            revoke()
        return decode(data)

    monkeypatch.setattr(assets, '_decode_text', record)
    if stage == 'defer':
        i.response.defer.side_effect = lambda **kw: revoke()
    if stage == 'read':
        first.read.side_effect = lambda: revoke() or b'hi'
    rt = Runtime(config, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(config, rt)
    try:
        await client.tree.group.commands['ask'](i, 'hello', attachment=first, attachment2=second)
        assert first.read.await_count == int(stage != 'defer')
        assert second.read.await_count == len(parsed) == int(stage == 'parse')
        assert not rt.provider.calls and not rt.history.items and not rt._active
        assert rt.quota.counts(303) == (0, 0) and not rt._last
        i.edit_original_response.assert_not_awaited()
    finally:
        await client.close()


@pytest.mark.parametrize('kind', ['slash', 'message', 'stats', 'stats-error'])
async def test_revoked_between_edits_or_during_report(config, monkeypatch, kind):
    fake_discord(monkeypatch)
    cfg = replace(config, reply_chunk_units=200)
    m = Message()
    i = interaction(m)
    actor = m.author
    m.guild.get_member = lambda uid: actor

    def revoke(*args, **kwargs):
        nonlocal actor
        actor = None
        if kind == 'stats-error':
            raise RuntimeError

    provider = FakeProvider()
    provider.complete = AsyncMock(return_value=Reply('text\n' * 100))
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        if kind == 'message':
            m.original.edit.side_effect = revoke
            await client.on_message(m)
            m.original.edit.assert_awaited_once()
            m.channel.send.assert_not_awaited()
        elif kind == 'slash':
            i.edit_original_response.side_effect = revoke
            await client.tree.group.commands['ask'](i, 'hello')
            i.edit_original_response.assert_awaited_once()
            i.followup.send.assert_not_awaited()
        else:
            report = rt.usage_meter.report(1, True)

            async def read(*args):
                revoke()
                return report

            rt.usage_meter.report_async = read
            await client.tree.group.commands['usage_stats'](i, export=True)
            i.edit_original_response.assert_not_awaited()
        assert not rt._active
    finally:
        await client.close()


@pytest.mark.parametrize('stage', ['plain', 'acquire', 'preview', 'tool', 'search', 'json', 'upload', 'format'])
async def test_provider_boundaries(config_factory, stage):
    allowed = True
    preview = AsyncMock()
    sent = []

    def revoke(*args):
        nonlocal allowed
        allowed = False

    def respond(request):
        sent.append(request.url.path)
        if stage != 'preview':
            revoke()
        if stage == 'plain':
            return direct_answer()
        if stage == 'upload':
            return httpx.Response(200, json={'key': 'synthetic-image'})
        if stage == 'format':
            return httpx.Response(200, json={'aiRecord': {'status': 'SUCCESS',
                'aiRecordDetail': {'resultObject': ['requires formatting']}}})
        if stage in ('tool', 'search'):
            return sse([call('current_time' if stage == 'tool' else 'web_search')])
        return answer('example')

    def http():
        return httpx.AsyncClient(base_url='https://example.invalid/', transport=httpx.MockTransport(respond))

    cfg = config_factory('onemin', onemin_interactive_enabled=stage != 'plain', url_read_enabled=False,
                         auto_search_tool_enabled=True, tool_max_rounds=1)
    provider = OneminAdapter(cfg, client=http(), extra_client=http())
    if stage == 'acquire':
        provider._acquire = AsyncMock(side_effect=revoke)
    if stage == 'preview':
        preview.side_effect = revoke
    files = (InputFile('a.png', b'\x89PNG\r\n\x1a\ndata'),) * 2 if stage == 'upload' else ()
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER, question='example', progress=preview, files=files,
                         web='on' if stage == 'format' else 'auto', json_output=stage in ('json', 'format'),
                         access_check=lambda: allowed)
        assert len(sent) == rt.usage_meter.report()['calls'] == int(stage != 'acquire')
        assert rt.quota.counts(303) == (1, 1) and not rt._active and not rt.history.items
        assert preview.await_count == int(stage == 'preview')
        check_access()
    finally:
        await rt.close()


async def test_revoke_while_bedrock_waits_for_a_worker(config_factory, monkeypatch):
    allowed = True
    sent = []

    async def after_revocation(fn, *args, **kwargs):
        nonlocal allowed
        allowed = False
        return fn(*args, **kwargs)

    def send(**kwargs):
        sent.append(1)
        return dict(output=dict(message=dict(content=[dict(text='answer')])))

    cfg = config_factory('bedrock', aws_region='us-east-1')
    provider = create_provider(cfg, bedrock_client=NS(converse=send))
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    monkeypatch.setattr(asyncio, 'to_thread', after_revocation)
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER, question='hello', access_check=lambda: allowed)
        assert not sent and rt.usage_meter.report()['calls'] == 0
        assert rt.quota.counts(303) == (1, 1) and not rt.history.items and not rt._active
    finally:
        await rt.close()
