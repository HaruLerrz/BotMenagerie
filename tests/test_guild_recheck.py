"""Exercise a real offline Client and Guild across request suspension points."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from botmenagerie.discord_bot import build_client
from link_fixtures import answer
from test_parity import Message
from test_search_modes import service
from test_slash_visibility import group, submit


def identity(number):
    return dict(id=str(number), username=f'example{number}', bot=number == 999,
                discriminator='0', avatar=None)


def attach(client):
    state = client._connection
    state.user = discord.ClientUser(state=state, data=identity(999))
    flags = discord.Permissions(view_channel=True, send_messages=True, read_message_history=True)
    room = dict(type=0, id='202', name='example', position=0, permission_overwrites=[])
    default = dict(name='@everyone', id='101', permissions=str(flags.value))
    guild = state._add_guild_from_data(dict(id='101', owner_id='404', name='example',
        roles=[default], channels=[room], members=[dict(user=identity(999), roles=[], flags=0)]))
    data = dict(id='123', application_id='999', type=2, version=1, token='dummy',
                guild_id='101', channel=room, attachment_size_limit=8388608,
                member=dict(user=identity(303), flags=0, roles=[]))
    event = discord.Interaction(data=data, state=state)
    assert client.get_guild(101) is guild is event.guild and guild.me.id == 999
    assert guild.get_member(303) is None  # The actor is available on the event.
    return event


def transition(client, mode):
    if mode == 'available':
        return
    previous = client.get_guild(101)
    state = client._connection
    with patch.object(state, 'dispatch'):
        state.parse_guild_delete({'id': '101', 'unavailable': mode == 'outage'})
    if mode == 'rejoin':
        attach(client)
    assert previous.me and previous.get_channel(202)  # Still reachable after removal.
    if mode == 'outage':
        assert previous.unavailable
    else:
        assert not previous.unavailable and client.get_guild(101) is not previous


async def dispatch(client, event, route, ack):
    if route == 'stats':
        await group(client).get_command('usage_stats').callback(event, export=True)
    elif route == 'ask':
        await submit(client, event)
    else:
        msg = Message(mentioned=route == 'mention', content='<@999> test' if route == 'mention' else 'test')
        msg.author, msg.channel, msg.guild, msg.reply = event.user, event.channel, event.guild, ack
        if route == 'reply':
            reply = Mock(spec=discord.Message, id=88, guild=msg.guild, channel=msg.channel,
                         author=client.user, flags=NS(ephemeral=False), content='earlier answer',
                         webhook_id=None, is_system=lambda: False)
            msg.reference = NS(channel_id=202, guild_id=101, message_id=88, resolved=reply)
        await client.on_message(msg)


@pytest.mark.parametrize('route', ['ask', 'mention', 'reply', 'stats'])
@pytest.mark.parametrize('when', ['ack', 'result'])
@pytest.mark.parametrize('mode', ['available', 'outage', 'removed', 'rejoin'])
async def test_request_bound_to_one_guild(config_factory, monkeypatch, route, when, mode):
    rt, calls = service(config_factory, message_content_intent=True, reply_to_bot_enabled=True,
                        reply_context_enabled=True, history_enabled=True, cooldown_seconds=0,
                        max_concurrent=1, stream=[answer(), answer()])
    client = build_client(rt.cfg, rt)
    edit = AsyncMock()
    extra = AsyncMock()
    stats = route == 'stats'
    source, method = ((rt.usage_meter, 'report_async') if stats
                      else (rt.provider, 'complete_external' if route == 'reply' else 'complete_interactive'))
    run = getattr(source, method)
    recovering = False

    async def acknowledge(*args, **kwargs):
        if when == 'ack' and not recovering:
            transition(client, mode)
        return NS(edit=edit)

    async def finish(*args, **kwargs):
        result = await run(*args, **kwargs)
        if when == 'result' and not recovering:
            edit.reset_mock()  # Earlier progress updates were authorized.
            transition(client, mode)
        return result

    ack = AsyncMock(side_effect=acknowledge)
    process = AsyncMock(side_effect=finish)
    monkeypatch.setattr(source, method, process)
    monkeypatch.setattr(discord.InteractionResponse, 'defer', ack)
    monkeypatch.setattr(discord.Interaction, 'edit_original_response', edit)
    monkeypatch.setattr(discord.Webhook, 'send', extra)
    monkeypatch.setattr(discord.TextChannel, 'send', extra)
    try:
        await dispatch(client, attach(client), route, ack)
        ack.assert_awaited_once()
        completed = mode == 'available'
        started = completed or when == 'result'
        billed = int(started and not stats)
        assert process.await_count == int(started)
        assert not rt._active and bool(rt._last) == bool(billed)
        assert rt.quota.counts(303) == (billed, billed)
        report = rt.usage_meter.report()
        assert report['questions'] == report['calls'] == len(calls) == billed
        assert bool(rt.history.items) == (completed and route in ('ask', 'mention'))
        if route == 'reply' and started:
            assert 'earlier answer' in calls[0][1]['messages'][-1]['content'] and 'tools' not in calls[0][1]
        extra.assert_not_called()
        if completed:
            assert edit.await_count
            if stats:
                assert edit.await_args.kwargs['attachments'][0].filename == 'usage-daily.csv'
        else:
            edit.assert_not_called()
            recovering = True
            await dispatch(client, attach(client), route, ack)
            assert edit.await_count and not rt._active
            assert len(calls) == billed + int(not stats)
    finally:
        await client.close()


@pytest.mark.parametrize('filled,lost', [(False, False), (True, False), (True, True)])
async def test_initial_partial_cache_can_fill_and_then_revoke(config_factory, monkeypatch, filled, lost):
    rt, calls = service(config_factory, stream=[answer()])
    client = build_client(rt.cfg, rt)
    event = attach(client)
    lookup = Mock(return_value=None)
    monkeypatch.setattr(client, 'get_guild', lookup)
    run = rt.provider.complete_interactive
    edit = AsyncMock()

    async def defer(**kwargs):
        assert lookup.called
        if filled:
            lookup.return_value = event.guild

    async def finish(*args, **kwargs):
        result = await run(*args, **kwargs)
        edit.reset_mock()
        if lost:
            lookup.return_value = None
        return result

    monkeypatch.setattr(discord.InteractionResponse, 'defer', AsyncMock(side_effect=defer))
    monkeypatch.setattr(discord.Interaction, 'edit_original_response', edit)
    monkeypatch.setattr(rt.provider, 'complete_interactive', finish)
    try:
        await submit(client, event)
        assert len(calls) == 1 and rt.quota.counts(303) == (1, 1)
        assert not rt._active and not client.intents.members
        assert bool(edit.await_count) == bool(rt.history.items) == (not lost)
    finally:
        await client.close()


@pytest.mark.parametrize('route', ['ask', 'mention', 'reply'])
@pytest.mark.parametrize('mode', ['available', 'outage', 'removed', 'rejoin'])
async def test_stop_between_parts(config_factory, monkeypatch, route, mode):
    rt, calls = service(config_factory, message_content_intent=True, reply_to_bot_enabled=True,
                        reply_context_enabled=True, reply_chunk_units=200, stream=[answer('text\n' * 100)])
    client = build_client(rt.cfg, rt)
    extra = AsyncMock()

    async def on_edit(*, content, **kwargs):
        if ' · 1/' in content:
            transition(client, mode)

    edit = AsyncMock(side_effect=on_edit)
    ack = AsyncMock(return_value=NS(edit=edit))
    monkeypatch.setattr(discord.InteractionResponse, 'defer', ack)
    monkeypatch.setattr(discord.Interaction, 'edit_original_response', edit)
    monkeypatch.setattr(discord.Webhook, 'send', extra)
    monkeypatch.setattr(discord.TextChannel, 'send', extra)
    try:
        await dispatch(client, attach(client), route, ack)
        assert ' · 1/' in edit.await_args.kwargs['content']
        assert bool(extra.await_count) == (mode == 'available')
        assert len(calls) == 1 and rt.quota.counts(303) == (1, 1) and not rt._active
    finally:
        await client.close()
