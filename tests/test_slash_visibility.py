"""Run real discord.py parameter transformation and callbacks without logging in."""
import time
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import discord
import pytest

from botmenagerie.discord_bot import build_client
from botmenagerie.providers import Capabilities, ProviderError, Reply
from botmenagerie.runtime import Quota, Runtime
from test_parity import FakeProvider, Message


def interaction(msg=None):
    msg = msg or Message()
    return NS(guild=msg.guild, guild_id=msg.guild.id, user=msg.author,
              channel=msg.channel, channel_id=msg.channel.id, _state=None,
              response=NS(send_message=AsyncMock(), defer=AsyncMock()),
              edit_original_response=AsyncMock(), followup=NS(send=AsyncMock()))


def group(client):
    return client.tree.get_commands(guild=discord.Object(id=101))[0]


async def submit(client, i, *options, question='test'):
    command = group(client).get_command('ask')
    payload = [dict(name='question', type=3, value=question)]
    payload.extend(dict(name=key, type=5, value=value) for key, value in options)
    i.data = dict(name=group(client).name, options=[dict(name='ask', type=1, options=payload)])
    namespace = discord.app_commands.Namespace(i, {}, payload)
    await command._invoke_with_namespace(i, namespace)


@pytest.mark.parametrize('default', [True, False])
@pytest.mark.parametrize('public', [None, True, False])
@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
async def test_visibility_matrix(config, default, public, locale):
    cfg = replace(config, public_default=default, command_group='forest', ui_locale=locale)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        assert group(client).name == 'forest'
        params = group(client).get_command('ask').parameters
        assert [p.name for p in params if p.required] == ['question']
        assert params[1].name == 'public' and params[1].default is default
        assert params[1].type == discord.AppCommandOptionType.boolean
        assert str(default).lower() in params[1].description
        assert ('公開' if locale == 'zh-TW' else 'public') in params[1].description
        assert [c.value for c in params[4].choices] == ['auto', 'on', 'off']
        assert [p.default for p in params[2:]] == [None, None, 'auto', False, False]
        i = interaction()
        await submit(client, i, *([] if public is None else [('public', public)]))
        private = not (default if public is None else public)
        i.response.defer.assert_awaited_once_with(ephemeral=private, thinking=True)
        i.edit_original_response.assert_awaited_once()
        assert list(rt.history.items) == [(101, 202, 303, private)]
        assert rt.quota.counts(303) == (1, 1) and not rt._active
    finally:
        await client.close()


@pytest.mark.parametrize('extra', [
    [('private', True)], [('private', False), ('public', True)], [('unknown', True)],
    [('public', False), ('public', True)], [('public', 'false')], [('public', 1)],
])
async def test_unknown_ambiguous_or_malformed_option_fails_closed(config, extra):
    rt = Runtime(config, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(config, rt)
    try:
        i = interaction()
        await submit(client, i, *extra)
        i.response.defer.assert_not_awaited()
        assert i.response.send_message.await_args.kwargs['ephemeral'] is True
        assert not rt.provider.calls and rt.quota.counts(303) == (0, 0) and not rt.history.items
    finally:
        await client.close()


@pytest.mark.parametrize('reason', ['empty', 'active', 'busy', 'cooldown', 'role', 'channel',
                                    'limit', 'disabled', 'invalid_web'])
async def test_reject_before_public_defer(config, reason):
    cfg = replace(config, max_concurrent=1, user_daily_limit=1, attachments_enabled=False)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    if reason in ('active', 'busy'):
        rt._active.add(303 if reason == 'active' else 404)
    if reason == 'cooldown':
        rt._last[303] = time.monotonic()
    if reason == 'limit':
        assert rt.quota.reserve(303, 1, 0)
    before = (rt._active.copy(), rt.quota.counts(303))
    try:
        i = interaction(Message(uid=404 if reason == 'role' else 303,
                                cid=909 if reason == 'channel' else 202))
        await group(client).get_command('ask').callback(
            i, '  ' if reason == 'empty' else 'hello', attachment=NS() if reason == 'disabled' else None,
            web='maybe' if reason == 'invalid_web' else 'auto')
        i.response.defer.assert_not_awaited()
        assert i.response.send_message.await_args.kwargs['ephemeral'] is True
        assert not rt.provider.calls and (rt._active, rt.quota.counts(303)) == before
    finally:
        await client.close()


@pytest.mark.parametrize('public', [True, False])
@pytest.mark.parametrize('kind', ['chunks', 'text', 'json', 'error'])
async def test_transport_visibility(config, public, kind):
    class Interactive(FakeProvider):
        capabilities = Capabilities(interactive_text=True)

        async def complete_interactive(self, *args, json_output, progress, **kwargs):
            if kind == 'json':
                assert json_output and progress is None
                return Reply('{"ok":true}', search_status='empty')
            if kind == 'error':
                raise ProviderError('Provider HTTP 429')
            await progress('preview')
            return Reply('word\n' * (65 if kind == 'chunks' else 200))

    cfg = replace(config, reply_chunk_units=200, reply_max_parts=2)
    rt = Runtime(cfg, Interactive(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        i = interaction()
        await submit(client, i, ('public', public), ('json_output', kind == 'json'))
        i.response.defer.assert_awaited_once_with(ephemeral=not public, thinking=True)
        edits = i.edit_original_response.await_args_list
        assert len(edits) == (2 if kind in ('chunks', 'text') else 1)
        if len(edits) == 2:
            assert 'preview' in edits[0].kwargs['content']
        files = [f.filename for f in edits[-1].kwargs.get('attachments', [])]
        assert files == {'text': ['answer.txt'], 'json': ['answer.json', 'search-sources.json']}.get(kind, [])
        if kind == 'chunks':
            i.followup.send.assert_awaited_once()
            assert i.followup.send.await_args.kwargs['ephemeral'] is (not public)
        else:
            i.followup.send.assert_not_awaited()
        if kind == 'error':
            assert '429' in edits[0].kwargs['content'] and not rt.history.items
        assert rt.quota.counts(303) == (1, 1) and not rt._active
    finally:
        await client.close()


@pytest.mark.parametrize('about', [True, False])
async def test_independent_visibility_and_owner_only_stats(config, about):
    assert not config.about_public and config.public_default
    cfg = replace(config, about_public=about, public_default=not about, allow_members=True)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    try:
        for key in ('about', 'usage', 'reset', 'help', 'usage_stats'):
            i = interaction(Message(uid=707))
            await group(client).get_command(key).callback(i)
            assert i.response.send_message.await_args.kwargs['ephemeral'] is (key != 'about' or not about)
            if key == 'usage_stats':
                assert 'Owner' in i.response.send_message.await_args.args[0]
        i = interaction()
        await group(client).get_command('usage_stats').callback(i, export=True)
        i.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        assert not rt.provider.calls and rt.quota.counts(303) == (0, 0)
    finally:
        await client.close()
