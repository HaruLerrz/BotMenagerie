"""A mixed question must stop before either reader or provider is used."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from botmenagerie import runtime
from botmenagerie.discord_bot import build_client
from link_fixtures import answer
from test_access_reply import reference
from test_parity import Message, fake_discord
from test_search_modes import service
from test_slash_visibility import group, interaction
from test_video_routing import OPTIONS, check_route, no_pages


VIDEO = 'https://www.youtube.com/watch?v=HYPlPtJInuY'
PAGE = 'https://www.python.org/about/'
PAGES = ' '.join(f'https://example.org/article/{n}' for n in range(8))
MIXED = [
    pytest.param(f'請比較 {VIDEO} 和 {PAGE}', id='plain'),
    pytest.param(f'請比較 {PAGE} 和 {VIDEO}', id='reverse'),
    pytest.param(f'{VIDEO}，{PAGE}', id='punctuation'),
    pytest.param(f'[{PAGE}]({VIDEO})與[{VIDEO}]({PAGE})', id='opposite-labels'),
    pytest.param(f'[甲]({PAGE})與[乙]({VIDEO})', id='adjacent'),
    pytest.param(f'{VIDEO}與[甲]({PAGE})', id='bare-video'),
    pytest.param(f'{PAGE}與[乙]({VIDEO})', id='bare-page'),
    pytest.param(f'{PAGES} {VIDEO}', id='video-after-eight'),
    pytest.param(' '.join([VIDEO] * 8 + [PAGE]), id='page-after-eight'),
]
WITH_FILE = f'{VIDEO} {PAGE}'
MIXED.append(pytest.param(WITH_FILE, id='attachment'))
ENTRIES = [(entry, mode) for entry in ('slash', 'explicit') for mode in ('auto', 'off', 'on')]
ENTRIES += [('mention', None), ('reply', None)]


@pytest.mark.parametrize('entry,web', ENTRIES)
@pytest.mark.parametrize('reading', [False, True])
@pytest.mark.parametrize('question', MIXED)
async def test_mixed_current_destinations(config_factory, monkeypatch, entry, web, reading, question):
    if web is None:
        fake_discord(monkeypatch)
    settings = OPTIONS | dict(url_read_enabled=reading, history_enabled=True, cooldown_seconds=60)
    rt, calls = service(config_factory, stream=[answer()], **settings)
    upload, notes = AsyncMock(), AsyncMock(return_value='offline')
    monkeypatch.setattr(rt.provider, '_upload', upload)
    monkeypatch.setattr(runtime, 'video_notes', notes)
    guards = (*no_pages(monkeypatch, rt), upload, notes)
    bot = build_client(rt.cfg, rt)
    item = NS(filename='data.png', size=8, read=AsyncMock()) if question == WITH_FILE else None
    try:
        if web is not None:
            event = interaction()
            options = {'read_links': True} if entry == 'explicit' else {}
            if web != 'auto':
                options['web'] = web
            if item:
                options['attachment'] = item
            await group(bot).get_command('ask').callback(event, question, **options)
            event.response.defer.assert_not_awaited()
            event.edit_original_response.assert_not_awaited()
            event.followup.send.assert_not_called()
            event.response.send_message.assert_awaited_once()
            assert event.response.send_message.await_args.kwargs['ephemeral']
            notice = event.response.send_message.await_args.args[0]
        else:
            reply = entry == 'reply'
            msg = Message(content=('' if reply else '<@999> ') + question, mentioned=not reply)
            if reply:
                reference(msg, uid=999, bot=True, text='context only')
            if item:
                msg.attachments = [item]
            await bot.on_message(msg)
            msg.channel.fetch_message.assert_not_awaited()
            msg.channel.send.assert_not_called()
            msg.reply.assert_awaited_once()
            msg.original.edit.assert_awaited_once()
            notice = msg.original.edit.await_args.kwargs['content']
        if item:
            item.read.assert_not_called()
        check_route(rt, calls, guards, None)
        assert 'https://' not in notice
        if entry == 'explicit' and not reading:
            assert 'reading is disabled' in notice
        else:
            assert 'YouTube videos and web pages separately' in notice
    finally:
        await bot.close()


@pytest.mark.parametrize('reading', [False, True])
@pytest.mark.parametrize('question,route', [
    ('請說明', 'completions'),
    (PAGE, 'completions'),
    (VIDEO, 'chat-with-ai'),
    (f'[{VIDEO}]({PAGE})', 'completions'),
    (f'[{PAGE}]({VIDEO})', 'chat-with-ai'),
    (f'{VIDEO}&next={PAGE}', 'chat-with-ai'),
    (f'{PAGE}?next={VIDEO}', 'completions'),
])
async def test_slash_default_uses_only_destinations(config_factory, monkeypatch, reading, question, route):
    rt, calls = service(config_factory, stream=[answer()], **(OPTIONS | dict(url_read_enabled=reading)))
    monkeypatch.setattr(runtime, 'video_notes', AsyncMock(return_value='offline'))
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        event = interaction()
        await group(bot).get_command('ask').callback(event, question, web='off')
        event.edit_original_response.assert_awaited()
        check_route(rt, calls, guards, route)
    finally:
        await bot.close()


async def test_disabled_options_and_mixed_help(config_factory, monkeypatch):
    settings = OPTIONS | dict(ui_locale='zh-TW', url_read_enabled=False, youtube_enabled=False, search_enabled=False)
    rt, calls = service(config_factory, **settings)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        commands = group(bot)
        for question, options, expected in (
            (VIDEO, {}, '停用 YouTube'),
            (PAGE, {'read_links': True}, '尚未開放讀取公開網址'),
            (f'{VIDEO} {PAGE}', {'web': 'on'}, '分開提問'),
        ):
            event = interaction()
            await commands.get_command('ask').callback(event, question, **options)
            event.response.defer.assert_not_awaited()
            assert expected in event.response.send_message.await_args.args[0]
        event = interaction()
        await commands.get_command('help').callback(event)
        assert '分開提問' in event.response.send_message.await_args.args[0]
        check_route(rt, calls, guards, None)
    finally:
        await bot.close()


@pytest.mark.parametrize('reply', [False, True])
async def test_mixed_does_not_bypass_gateway_access(config_factory, monkeypatch, reply):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **OPTIONS)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content=('' if reply else '<@999> ') + f'{VIDEO} {PAGE}', mentioned=not reply)
        reference(msg, uid=999, bot=True)
        msg.reference.resolved = None
        msg.channel.permissions_for = lambda user: NS(view_channel=False, read_message_history=False)
        await bot.on_message(msg)
        msg.channel.fetch_message.assert_not_called()
        msg.channel.send.assert_not_called()
        msg.reply.assert_not_called()
        check_route(rt, calls, guards, None)
    finally:
        await bot.close()
