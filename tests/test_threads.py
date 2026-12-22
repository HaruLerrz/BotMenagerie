"""Credential-free thread authorization, isolation and delivery regression tests."""
import asyncio
import sys
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from botmenagerie.config import Config, GuildRoute
from botmenagerie.discord_bot import build_client
from botmenagerie.routing import ChannelScope, authorized, resolve_channel_scope
from botmenagerie.runtime import AccessError, Quota, Runtime
from test_parity import FakeProvider, Message, fake_discord, make_env


class Thread:
    def __init__(self, guild, cid=901, parent=202, *, archived=False, locked=False,
                 private=False, actor_member=True, bot_member=True, actor_manage=False,
                 bot_manage=False, actor_view=True, actor_send=True, bot_view=True,
                 bot_send=True, bot_history=True, parent_cached=True):
        self.guild, self.id, self.parent_id = guild, cid, parent
        self.parent = NS(id=parent, guild=guild) if parent_cached else None
        self.archived, self.locked, self.private = archived, locked, private
        self.actor_member = actor_member
        self.me = NS(id=999) if bot_member else None
        guild.me = NS(id=999)
        self.actor_perms = NS(view_channel=actor_view, send_messages_in_threads=actor_send, read_message_history=True,
                              manage_threads=actor_manage)
        self.bot_perms = NS(view_channel=bot_view, send_messages_in_threads=bot_send,
                            read_message_history=bot_history, manage_threads=bot_manage)
        self.send, self.fetch_message = AsyncMock(), AsyncMock()

    def permissions_for(self, member):
        return self.bot_perms if member.id == 999 else self.actor_perms

    def is_private(self):
        return self.private

    def get_member(self, uid):
        return NS(id=uid) if self.actor_member else None


def threaded(*, cid=901, parent=202, gid=101, uid=303, roles=(), **kwargs):
    m = Message(cid=cid, gid=gid, uid=uid, roles=roles)
    m.channel = Thread(m.guild, cid, parent, **kwargs)
    return m


def scope_for(m):
    return resolve_channel_scope(m.channel, m.guild.id, m.channel.id, m.author, thread_type=Thread)


def interaction(m):
    return NS(guild=m.guild, guild_id=m.guild.id, channel=m.channel, channel_id=m.channel.id,
              user=m.author, response=NS(send_message=AsyncMock(), defer=AsyncMock()),
              edit_original_response=AsyncMock(), followup=NS(send=AsyncMock()))


def test_config_toggle(tmp_path):
    env = make_env(tmp_path)
    assert Config.from_env(env, root=tmp_path).threads_enabled
    assert not Config.from_env(env | {'THREADS_ENABLED': 'false'}, root=tmp_path).threads_enabled
    with pytest.raises(ValueError):
        Config.from_env(env | {'THREADS_ENABLED': 'maybe'}, root=tmp_path)


@pytest.mark.parametrize('kwargs', [
    {'archived': True}, {'locked': True}, {'parent_cached': False}, {'parent': 901},
    {'parent': 0}, {'actor_view': False}, {'actor_send': False}, {'bot_view': False},
    {'bot_send': False}, {'bot_history': False}, {'private': True, 'actor_member': False},
    {'private': True, 'bot_member': False},
])
def test_unusable_thread_fails_closed(kwargs):
    assert scope_for(threaded(**kwargs)) is None


def test_parent_native_type_and_bound_scope(config):
    m = threaded()
    scope = scope_for(m)
    assert scope == ChannelScope(101, 901, 303, 202)
    assert authorized(config, 101, 901, 303, set(), scope=scope)
    assert not authorized(config, 101, 901, 303, set())
    assert not authorized(config, 101, 902, 303, set(), scope=scope)
    assert not authorized(config, 101, 901, 304, set(), scope=scope)
    assert not authorized(config, 404, 901, 303, set(), scope=scope)
    assert not authorized(replace(config, threads_enabled=False), 101, 901, 303, set(), scope=scope)
    assert not authorized(config, 101, 901, 303, set(), scope=ChannelScope(101, 901, 303, 901))
    fake = NS(id=901, parent_id=202)
    assert resolve_channel_scope(fake, 101, 901, m.author, thread_type=Thread).parent_channel_id is None
    m.channel.parent.guild = NS(id=404)
    assert scope_for(m) is None


def test_private_and_independent_guild_routes(config):
    assert scope_for(threaded(private=True)) is not None
    assert scope_for(threaded(private=True, actor_member=False, actor_manage=True,
                              bot_member=False, bot_manage=True)) is not None
    cfg = replace(config, additional_guilds=(GuildRoute(404, 505, True, 606),))
    for gid, parent, roles, expected in [(404, 505, {606}, True), (404, 505, set(), False),
                                        (404, 202, {606}, False), (101, 202, {606}, False),
                                        (999, 505, {606}, False)]:
        scope = scope_for(threaded(gid=gid, parent=parent, uid=707, roles=roles))
        assert authorized(cfg, gid, 901, 707, roles, scope=scope) is expected


@pytest.mark.asyncio
async def test_runtime_thread_history_and_quota(config):
    cfg = replace(config, cooldown_seconds=0)
    provider = FakeProvider()
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    try:
        async def ask(cid, private=False, question='first', scope=None):
            return await rt.ask(guild_id=101, channel_id=cid, user_id=303, private=private,
                                question=question, scope=scope)
        with pytest.raises(AccessError):
            await ask(901)
        with pytest.raises(AccessError):
            await ask(902, scope=scope_for(threaded()))
        assert rt.quota.counts(303) == (0, 0) and not provider.calls
        await ask(202, question='parent')
        a, b = scope_for(threaded()), scope_for(threaded(cid=902))
        await ask(901, scope=a, question='thread-a')
        await ask(902, scope=b, question='thread-b')
        await ask(901, private=True, scope=a, question='private-a')
        assert all(not call[1] for call in provider.calls)
        await ask(901, scope=a, question='second-a')
        assert provider.calls[-1][1][0].content == 'thread-a'
        rt.reset(101, 901, 303)
        assert not rt.history.get((101, 901, 303, False))
        assert not rt.history.get((101, 901, 303, True))
        assert rt.history.get((101, 202, 303, False))[0].content == 'parent'
        assert rt.history.get((101, 902, 303, False))[0].content == 'thread-b'
        assert rt.quota.counts(303) == (5, 5)
    finally:
        await rt.close()


@pytest.mark.asyncio
async def test_discord_thread_mentions_slash_reset_and_hints(config, monkeypatch):
    fake_discord(monkeypatch)
    monkeypatch.setattr(sys.modules['discord'], 'Thread', Thread, raising=False)
    cfg = replace(config, cooldown_seconds=0, message_content_intent=True)
    provider = FakeProvider()
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    commands = client.tree.group.commands
    try:
        a, b = threaded(), threaded(cid=902)
        await client.on_message(a)
        await client.on_message(b)
        assert a.original.edit.await_count == b.original.edit.await_count == 1
        assert not provider.calls[-1][1]
        i = interaction(a)
        await commands['ask'](i, 'private', public=False)
        i.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        i.edit_original_response.assert_awaited_once()
        assert not provider.calls[-1][1]
        await commands['reset'](i)
        assert not rt.history.get((101, 901, 303, False))
        assert not rt.history.get((101, 901, 303, True))
        assert rt.history.get((101, 902, 303, False))
        x, y = threaded(cid=903, parent=700), threaded(cid=904, parent=700)
        await client.on_message(x)
        await client.on_message(x)
        await client.on_message(y)
        x.reply.assert_awaited_once()
        y.reply.assert_awaited_once()
        assert '<#202>' in x.reply.await_args.args[0]
        wrong = interaction(x)
        await commands['help'](wrong)
        assert wrong.response.send_message.await_args.kwargs['ephemeral']
        assert '<#202>' in wrong.response.send_message.await_args.args[0]
        for bad in [threaded(archived=True), threaded(locked=True), threaded(private=True, actor_member=False),
                    threaded(bot_send=False), threaded(uid=707), threaded(gid=999)]:
            await client.on_message(bad)
            bad.reply.assert_not_awaited()
            bad.channel.send.assert_not_awaited()
        assert len(provider.calls) == 3 and rt.quota.counts(303) == (3, 3)
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_disabled_threads_and_archive_during_answer(config, monkeypatch):
    fake_discord(monkeypatch)
    monkeypatch.setattr(sys.modules['discord'], 'Thread', Thread, raising=False)
    cfg = replace(config, threads_enabled=False, cooldown_seconds=0)
    provider = FakeProvider()
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        m = threaded()
        await client.on_message(m)
        assert '<#202>' in m.reply.await_args.args[0] and not provider.calls
        await client.on_message(Message())
        assert len(provider.calls) == 1
    finally:
        await client.close()
    cfg = replace(cfg, threads_enabled=True)
    provider = FakeProvider()
    provider.wait = asyncio.Event()
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        m = threaded()
        task = asyncio.create_task(client.on_message(m))
        for _ in range(10):
            if provider.calls:
                break
            await asyncio.sleep(0)
        assert len(provider.calls) == 1
        m.channel.archived = True
        provider.wait.set()
        await task
        assert not rt.history.items and not rt._active and rt.quota.counts(303) == (1, 1)
        m.original.edit.assert_not_awaited()
        m.channel.send.assert_not_awaited()
    finally:
        await client.close()
