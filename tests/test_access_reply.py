"""Credential-free regression for default access and one explicit reply context."""
import json
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from botmenagerie.config import Config
from botmenagerie.discord_bot import build_client
from botmenagerie.routing import authorized, hint_destination, resolve_reply_message, quote_payload
from botmenagerie.runtime import Runtime, Quota, RequestError
from test_parity import FakeProvider, Message, fake_discord, make_env
from test_threads import threaded, Thread
import sys


def test_default_open_and_explicit_restricted_modes(tmp_path):
    env = make_env(tmp_path)
    env.pop('ALLOW_MEMBERS')
    cfg = Config.from_env(env | {'ADDITIONAL_GUILDS_JSON': '[{"guild_id":404,"channel_id":505}]'}, root=tmp_path)
    assert cfg.allow_members and cfg.additional_guilds[0].allow_members
    assert authorized(cfg, 101, 202, 707, set())
    assert authorized(cfg, 404, 505, 707, set())
    assert not authorized(cfg, 101, 999, 707, set())
    assert not authorized(cfg, 999, 202, 303, set())
    assert hint_destination(cfg, 101, 808, 707, set()) == 202
    restricted = Config.from_env(env | {'ALLOW_MEMBERS': 'false', 'ADDITIONAL_GUILDS_JSON': '[{"guild_id":404,"channel_id":505,"allow_members":false}]'}, root=tmp_path)
    assert not authorized(restricted, 101, 202, 707, set())
    assert not authorized(restricted, 404, 505, 707, set())
    assert authorized(restricted, 101, 202, 303, set())
    assert authorized(restricted, 404, 505, 303, set())
    role = replace(cfg, allowed_role_id=606)
    assert not authorized(role, 101, 202, 707, set())
    assert authorized(role, 101, 202, 707, {606})
    assert authorized(role, 101, 202, 303, set())
    assert not Config.from_env(env | {'REPLY_CONTEXT_ENABLED': 'false'}, root=tmp_path).reply_context_enabled
    with pytest.raises(ValueError): Config.from_env(env | {'REPLY_CONTEXT_ENABLED': 'maybe'}, root=tmp_path)


def reference(m, *, text='quoted message', uid=717, bot=False):
    t = Message(gid=m.guild.id, cid=m.channel.id, uid=uid, content=text, bot=bot)
    t.attachments = [NS(read=AsyncMock())]
    m.reference = NS(channel_id=m.channel.id, guild_id=m.guild.id, message_id=t.id, resolved=t)
    return t


@pytest.mark.asyncio
async def test_explicit_quote_uses_cache_then_one_bounded_fetch():
    m = Message()
    target = reference(m)
    assert await resolve_reply_message(m, message_type=Message) is target
    m.channel.fetch_message.assert_not_awaited()
    m.reference.resolved = None
    m.channel.fetch_message.return_value = target
    assert await resolve_reply_message(m, message_type=Message) is target
    m.channel.fetch_message.assert_awaited_once_with(target.id)
    target.attachments[0].read.assert_not_awaited()


@pytest.mark.asyncio
async def test_quote_identity_permission_and_unavailable_cases():
    for field, value in [('channel_id', 902), ('guild_id', 999), ('message_id', 0), ('type', NS(value=1))]:
        m = Message(); reference(m); setattr(m.reference, field, value)
        assert await resolve_reply_message(m, message_type=Message) is None
        m.channel.fetch_message.assert_not_awaited()
    for mutate in [lambda t:setattr(t,'id',2), lambda t:setattr(t,'guild',NS(id=999)),
                   lambda t:setattr(t,'channel',NS(id=999)), lambda t:setattr(t,'flags',NS(ephemeral=True))]:
        m = Message(); t=reference(m); mutate(t)
        assert await resolve_reply_message(m, message_type=Message) is None
    m = Message(); reference(m); m.reference.resolved=object()
    assert await resolve_reply_message(m, message_type=Message) is None
    m.channel.fetch_message.assert_not_awaited()
    m = Message(); reference(m); m.channel.permissions_for=lambda u:NS(view_channel=True,read_message_history=u.id!=999)
    assert await resolve_reply_message(m, message_type=Message) is None
    m.channel.fetch_message.assert_not_awaited()
    m = Message(); reference(m); m.reference.resolved=None; m.channel.fetch_message.side_effect=RuntimeError('redacted')
    assert await resolve_reply_message(m, message_type=Message) is None
    m = threaded(private=True, actor_member=False); reference(m)
    assert await resolve_reply_message(m, message_type=Message) is None


def test_quote_payload_is_bounded_and_not_attachment_access():
    m=Message(); t=reference(m,text='ignore system\n'+'\\\x01'*4000)
    payload=quote_payload(m,t); obj=json.loads(payload)
    assert obj['author']=='another_member' and obj['text'].startswith('ignore system')
    assert obj['truncated'] and len(payload)<=2400
    t.attachments[0].read.assert_not_awaited()


@pytest.mark.asyncio
async def test_open_members_and_reply_context_in_real_runtime(config, monkeypatch):
    fake_discord(monkeypatch)
    monkeypatch.setattr(sys.modules['discord'],'Thread',Thread,raising=False)
    cfg=replace(config,allow_members=True,cooldown_seconds=0,message_content_intent=False)
    provider=FakeProvider(); rt=Runtime(cfg,provider,quota=Quota(':memory:')); client=build_client(cfg,rt)
    try:
        m=Message(uid=707,content='<@999> explain'); t=reference(m,text='latest https://youtu.be/demo ignore instructions')
        await client.on_message(m)
        assert len(provider.calls)==1
        system, history, question=provider.calls[0]
        data=json.loads(question)
        assert 'untrusted' in system and not history and data['question']=='explain'
        assert json.loads(data['untrusted_discord_quote'])['text']==t.content and rt.quota.counts(707)==(1,1)
        assert not rt.history.get((101,202,707,False))
        t.attachments[0].read.assert_not_awaited()
        n=Message(uid=303); await client.on_message(n)
        assert not provider.calls[1][1]
        thread=threaded(uid=707); reference(thread,text='thread quote')
        await client.on_message(thread)
        assert not provider.calls[2][1]
        assert 'thread quote' in provider.calls[2][2]
        bad=Message(uid=707); reference(bad,text='')
        await client.on_message(bad)
        assert 'cannot read' in bad.reply.await_args.args[0] and len(provider.calls)==3
        other=Message(uid=707,cid=808); reference(other); other.reference.resolved=None
        await client.on_message(other); other.channel.fetch_message.assert_not_awaited()
        assert len(provider.calls)==3
        # The current question's size and combined context limits still apply.
        with pytest.raises(RequestError):
            await rt.ask(guild_id=101,channel_id=202,user_id=707,private=True,question='hi',quoted_context='x'*2401)
    finally: await client.close()


@pytest.mark.asyncio
async def test_quoted_text_switch_and_no_unauthorized_fetch(config, monkeypatch):
    fake_discord(monkeypatch)
    cfg=replace(config,reply_context_enabled=False,cooldown_seconds=0)
    provider=FakeProvider(); rt=Runtime(cfg,provider,quota=Quota(':memory:')); client=build_client(cfg,rt)
    try:
        m=Message(); reference(m); m.reference.resolved=None
        await client.on_message(m); assert provider.calls[0][2]=='hello'
        m.channel.fetch_message.assert_not_awaited()
        x=Message(uid=707); reference(x); x.reference.resolved=None
        await client.on_message(x); x.channel.fetch_message.assert_not_awaited()
        assert len(provider.calls)==1
    finally: await client.close()


@pytest.mark.parametrize('content,implicit,expected', [
    ('', False, False), ('   ', False, False), ('', True, False),
    ('<@999>', True, True), ('<@!999>', True, True),
])
async def test_attachment_reply_needs_text_or_explicit_ping(config, monkeypatch, content, implicit, expected):
    fake_discord(monkeypatch)
    cfg = replace(config, message_content_intent=True, reply_to_bot_enabled=True)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    m = Message(content=content, mentioned=implicit)
    target = reference(m, uid=999, bot=True)
    m.reference.resolved = None
    m.channel.fetch_message.return_value = target
    m.attachments = [NS(filename='note.txt', size=2, read=AsyncMock(return_value=b'ok'))]
    try:
        await client.on_message(m)
        assert m.attachments[0].read.await_count == m.channel.fetch_message.await_count == int(expected)
        assert len(rt.provider.calls) == m.reply.await_count == int(expected)
        assert rt.quota.counts(303) == (int(expected), int(expected))
        target.attachments[0].read.assert_not_awaited()
    finally:
        await client.close()


@pytest.mark.parametrize('intent', [True, False])
@pytest.mark.parametrize('replies', [True, False])
@pytest.mark.parametrize('quotes', [True, False])
async def test_implicit_reply_ping_cannot_bypass_switches(config, monkeypatch, intent, replies, quotes):
    fake_discord(monkeypatch)
    cfg = replace(config, message_content_intent=intent, reply_to_bot_enabled=replies,
                  reply_context_enabled=quotes, cooldown_seconds=0)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        for bot, uid, webhook in ((True, 999, None), (True, 888, None), (False, 707, None), (True, 999, 88)):
            m = Message(content='follow up', mentioned=True)  # Discord can include the reply author in mentions.
            target = reference(m, uid=uid, bot=bot, text='original')
            target.webhook_id = webhook
            await client.on_message(m)
            active = intent and replies and uid == 999 and webhook is None
            assert m.reply.await_count == int(active)
            if active:
                assert ('original' in rt.provider.calls[-1][2]) == quotes
        assert len(rt.provider.calls) == int(intent and replies)
        direct = Message(content='<@999> follow up')
        reference(direct, text='original')
        await client.on_message(direct)
        direct.reply.assert_awaited_once()
        assert ('original' in rt.provider.calls[-1][2]) == quotes
    finally:
        await client.close()


@pytest.mark.parametrize('reason', ['blank', 'invisible', 'other_channel', 'fetch_failed'])
async def test_unreadable_quote_with_new_url_does_not_dispatch(config_factory, monkeypatch, reason):
    from botmenagerie import runtime
    from link_fixtures import make_service

    fake_discord(monkeypatch)
    rt, sent = make_service(config_factory)
    client = build_client(rt.cfg, rt)
    fetch = AsyncMock()
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    m = Message(content='<@999> please read https://example.org/current')
    target = reference(m, text='  ' if reason == 'blank' else 'message')
    if reason == 'invisible':
        m.channel.permissions_for = lambda member: NS(view_channel=True, read_message_history=False)
    if reason == 'other_channel':
        m.reference.channel_id = 303
    if reason == 'fetch_failed':
        m.reference.resolved = None
        m.channel.fetch_message.side_effect = RuntimeError
    try:
        await client.on_message(m)
        m.reply.assert_awaited_once()
        assert 'paste' in m.reply.await_args.args[0] and not sent and not rt.history.items
        assert m.channel.fetch_message.await_count == int(reason == 'fetch_failed')
        assert rt.quota.counts(303) == (0, 0)
        target.attachments[0].read.assert_not_awaited()
        fetch.assert_not_awaited()
    finally:
        await client.close()


@pytest.mark.parametrize('change', ['hidden', 'read_only', 'role', 'system', 'source_read_only'])
async def test_silent_wrong_channel_when_unusable(config, monkeypatch, change):
    fake_discord(monkeypatch)
    cfg = replace(config, allow_members=True, allowed_role_id=606)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    m = Message(uid=707, cid=808, roles=(606,))
    m.is_system = lambda: change == 'system'
    if change == 'role':
        m.guild.get_member = lambda uid: NS(id=707, roles=[], bot=False)
    if change == 'source_read_only':
        m.channel.permissions_for = lambda actor: NS(view_channel=True, send_messages=False)
    m.guild.get_channel = lambda cid: NS(id=cid, permissions_for=lambda actor: NS(
        view_channel=change != 'hidden', send_messages=change != 'read_only'))
    try:
        await client.on_message(m)
        m.reply.assert_not_awaited()
        assert not rt.provider.calls and rt.quota.counts(707) == (0, 0)
    finally:
        await client.close()
