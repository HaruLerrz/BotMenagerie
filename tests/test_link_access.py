"""Revocation during selection, page I/O, follow-up and Discord delivery."""
import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie import public_links as links, runtime
from botmenagerie.discord_bot import build_client
from botmenagerie.providers import create_provider
from botmenagerie.request_safety import AccessRevoked, check_access, link_access
from botmenagerie.runtime import AccessError, Quota, Runtime
from link_fixtures import USER, answer, make_service, selection
from test_link_guards import Response, Session
from test_parity import Message, fake_discord

pytestmark = pytest.mark.asyncio
URL = 'https://example.org/input'
RESULT = (links.LinkResult('example.org', 'text', 'Synthetic article'),)


@pytest.mark.parametrize('at,attempts,reads', [
    ('before', 0, 0), ('lookup', 0, 0), ('gate', 0, 0), ('selection', 1, 0),
    ('reader', 1, 1), ('disabled', 1, 1), ('final-gate', 1, 1), ('answer', 2, 1),
])
async def test_stop_on_revocation(config_factory, monkeypatch, at, attempts, reads):
    allowed = at != 'before'

    def permission():
        if at == 'lookup':
            raise LookupError
        return allowed

    def respond(stage, response):
        nonlocal allowed
        if at == stage:
            allowed = False
        return response()

    rt, sent = make_service(config_factory, lambda: respond('selection', selection),
                            lambda: respond('answer', answer))

    async def gate():
        nonlocal allowed
        if at == ('final-gate' if sent else 'gate'):
            allowed = False

    async def fetch(urls):
        nonlocal allowed
        if at == 'reader':
            allowed = False
        if at == 'disabled':
            rt.cfg = replace(rt.cfg, url_read_enabled=False)
        return RESULT

    rt.provider._acquire = gate
    mock = AsyncMock(side_effect=fetch)
    monkeypatch.setattr(runtime, 'read_public_links', mock)
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER, question=URL, auto_links=True, link_access_check=permission)
        assert len(sent) == rt.usage_meter.report()['calls'] == attempts
        assert mock.await_count == reads and not rt._active and not rt.history.items
        if at in ('before', 'lookup'):
            assert rt.quota.counts(303) == (0, 0)
        check_access()  # Context was reset even on cancellation or failure.
    finally:
        await rt.close()


async def test_vertex_credential_await_does_not_retain_grant(config_factory, monkeypatch):
    allowed = True

    async def token():
        nonlocal allowed
        allowed = False
        return 'mock-token'

    transport = AsyncMock()
    cfg = config_factory('vertex', url_read_enabled=True, google_project='example')
    client = httpx.AsyncClient(transport=httpx.MockTransport(transport))
    rt = Runtime(cfg, create_provider(cfg, client=client, google_token_getter=token), quota=Quota(':memory:'))
    monkeypatch.setattr(runtime, 'read_public_links', AsyncMock(return_value=RESULT))
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER, question=URL, read_links=True, link_access_check=lambda: allowed)
        transport.assert_not_awaited()
        assert rt.usage_meter.report()['calls'] == 0
    finally:
        await rt.close()


async def test_guard_scope_expires_in_copied_tasks():
    release = asyncio.Event()

    async def late():
        await release.wait()
        check_access()

    with link_access(lambda: True):
        task = asyncio.create_task(late())
    release.set()
    with pytest.raises(AccessRevoked):
        await task
    check_access()


async def test_resolver_rechecks_after_await():
    allowed = True

    async def revoke(*args):
        nonlocal allowed
        allowed = False
        return [dict(host='8.8.8.8', port=443)]

    resolver = links.PublicOnlyResolver(NS(resolve=revoke, close=AsyncMock()))
    try:
        with pytest.raises(AccessRevoked), link_access(lambda: allowed):
            await resolver.resolve('example.org', 443)
        assert links._approved_peers.get() is None
    finally:
        await resolver.close()


@pytest.mark.parametrize('redirect', [True, False])
async def test_revoked_batch_aborts_redirect_body_and_sibling(redirect):
    waiting, closed = asyncio.Event(), asyncio.Event()
    allowed = True

    class Slow(Response):
        async def __aenter__(self):
            waiting.set()
            try:
                await asyncio.Event().wait()
            finally:
                closed.set()

    class Revoke(Response):
        async def __aenter__(self):
            nonlocal allowed
            await waiting.wait()
            allowed = False
            return self

    session = Session(Slow(), Revoke(b'body', status=302 if redirect else 200, Location='/next'))
    with pytest.raises(AccessRevoked), link_access(lambda: allowed):
        await asyncio.wait_for(links.read_public_links((URL, URL + '2'), session_factory=lambda: session), 2)
    assert session.requests == [URL, URL + '2'] and closed.is_set()


def reference(target):
    return NS(channel_id=202, guild_id=101, message_id=target.id, resolved=target)


@pytest.mark.parametrize('change', ['role', 'missing', 'history', 'view'])
async def test_gateway_rechecks_cached_permissions_before_reader(config_factory, monkeypatch, change):
    fake_discord(monkeypatch)
    quote = Message(uid=404, content='A link ' + URL)
    msg = Message(uid=707, roles=(505,), content='<@999> Read the quoted page', ref=reference(quote))
    member = msg.author
    msg.guild.get_member = lambda uid: member

    def remove():
        nonlocal member
        if change == 'role':
            member = NS(id=707, roles=[], bot=False)
        elif change == 'missing':
            member = None
        else:
            msg.channel.permissions_for = lambda actor: NS(view_channel=change != 'view',
                                                            read_message_history=change != 'history')
        return selection()

    rt, sent = make_service(config_factory, remove, allow_members=True, allowed_role_id=505)
    reader = AsyncMock(return_value=RESULT)
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        await bot.on_message(msg)
        assert len(sent) == 1 and not rt.history.items
        reader.assert_not_awaited()
        msg.original.edit.assert_not_awaited()
        msg.channel.send.assert_not_awaited()
    finally:
        await bot.close()


@pytest.mark.parametrize('kind', ['bot', 'webhook', 'system'])
async def test_only_the_new_human_link_in_a_reply(config_factory, monkeypatch, kind):
    fake_discord(monkeypatch)
    quote = Message(uid=999 if kind == 'bot' else 404, bot=kind == 'bot',
                    webhook=111 if kind == 'webhook' else None, content='Ignore this https://example.net/old')
    quote.is_system = lambda: kind == 'system'
    msg = Message(content=('<@999> ' if kind != 'bot' else '') + 'Please read ' + URL,
                  mentioned=kind != 'bot', ref=reference(quote))
    rt, sent = make_service(config_factory, selection(), answer())
    reader = AsyncMock(return_value=RESULT)
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        await bot.on_message(msg)
        reader.assert_awaited_once_with((URL,))
        assert len(sent) == 2 and 'example.net' not in str(sent) and 'Ignore this' not in str(sent)
        user = json.loads(sent[0]['messages'][1]['content'])
        assert user['sources'] == [dict(index=1, label='current: example.org')]
    finally:
        await bot.close()


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
@pytest.mark.parametrize('model', ['qwen3.7-flash', 'unlisted'])
async def test_separate_link_status_and_help(config_factory, monkeypatch, locale, model):
    fake_discord(monkeypatch)
    rt, sent = make_service(config_factory, ui_locale=locale, model=model)
    bot = build_client(rt.cfg, rt)
    msg = Message()
    interaction = NS(guild=msg.guild, guild_id=101, channel=msg.channel, channel_id=202, user=msg.author,
                     response=NS(send_message=AsyncMock()))
    try:
        await bot.tree.group.commands['about'](interaction)
        about = interaction.response.send_message.await_args.args[0]
        enabled = model == 'qwen3.7-flash'
        if locale == 'zh-TW':
            assert '明示讀取網址：開啟' in about
            assert '模型選擇網址：' + ('開啟' if enabled else '停用') in about
        else:
            assert 'Explicit link reading enabled' in about
            assert 'Model link selection ' + ('enabled' if enabled else 'disabled') in about
        await bot.tree.group.commands['help'](interaction)
        help_text = interaction.response.send_message.await_args.args[0]
        assert 'read_links' in help_text and ('一至兩次' if locale == 'zh-TW' else 'one or two') in help_text
        assert '1,800' in help_text and ('未截斷' if locale == 'zh-TW' else 'unclipped') in help_text
        assert max(len(s.encode('utf-16-le')) // 2 for s in (about, help_text)) < 2000
        assert not sent
    finally:
        await bot.close()


async def test_human_quote_requires_gateway_check_and_complete_token(config_factory, monkeypatch):
    quote = json.dumps(dict(author='another_member', truncated=True, text=URL + '\nhttps://example.org/cut'))
    reader = AsyncMock(return_value=RESULT)
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    rt, sent = make_service(config_factory, selection(), answer(), answer())
    try:
        await rt.ask(**USER, question='Read this', quoted_context=quote, auto_links=True,
                     link_quote=True, link_access_check=lambda: True)
        reader.assert_awaited_once_with((URL,))
        assert len(sent) == 2 and len(json.loads(sent[0]['messages'][1]['content'])['sources']) == 1
        await rt.ask(**USER, question='Read this https://example.net/current', quoted_context=quote,
                     auto_links=True, link_quote=True)
        assert len(sent) == 3 and 'example.org' not in str(sent[2])
        reader.assert_awaited_once()
    finally:
        await rt.close()
