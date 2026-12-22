"""Offline transport from provider fragments to the next actual request."""
from contextlib import asynccontextmanager
from itertools import count
import json
from types import SimpleNamespace

import pytest

from botmenagerie import discord_bot
from link_fixtures import answer
from test_parity import Message, delta, sse
from test_search_modes import service
from test_slash_visibility import group, interaction

KEY = (101, 202, 303, True)
HEADER = '**Forest · qwen3.7-flash**'
pytestmark = pytest.mark.asyncio
SOURCE = 'https://example.org/one'
RAW_JSON = '\n  {"資料":"請不要儲存！!!!! 💦💦","row":"软件"}\t\n'
TABLE = '| 原稿 | 語氣 |\n| --- | --- |\n| 對不起對不起 | !!!! 💦💦 |'
LINE = '💦' * 869 + '🪐🪐'
PAGES = '\n' + LINE + '\r\n\r\n' + LINE + '\n\n\n' + LINE + '\n  @everyone <@123>!!\n'
FENCE = '```py\nprint("软件!!💦")\n```'
PIECES = [
    ('\n  引文「對不起', '對不起對不起」\t\n\n請不要儲存！!!！!  \n'),
    ('🪐🐿️💦', '💦🐿️🪐🪐'),
    ('  哈哈　', '　哈哈哈？？？？？？？!!!!\r\n\r\n\n\n'),
    ('請看 https://example.org/软件?q=!!!!\n', '`软件💦!!!!`\n' + FENCE),
]
PREVIOUS = '舊內容!!!! 💦💦'


def check_pages(edit, send):
    pages = [edit.await_args.kwargs['content']] + [c.args[0] for c in send.await_args_list]
    assert len(pages) >= 2
    for n, part in enumerate(pages, 1):
        assert part.split('\n', 1)[0] == f'{HEADER} · {n}/{len(pages)}'
        assert len(part.split('\n', 1)[1].encode('utf-16-le')) <= 2 * 1750
    for content in pages + [c.kwargs['content'] for c in edit.await_args_list]:
        assert len(content.encode('utf-16-le')) <= 2 * 2000
    assert ''.join(p.split('\n', 1)[1] for p in pages) == PAGES
    for call in [*edit.await_args_list, *send.await_args_list]:
        assert call.kwargs['allowed_mentions'].to_dict()['parse'] == []


@asynccontextmanager
async def session(factory, **options):
    rt, calls = service(factory, bot_name='Forest', model='qwen3.7-flash', ui_locale='zh-TW',
                        cooldown_seconds=0, message_content_intent=True, **options)
    client = discord_bot.build_client(rt.cfg, rt)
    try:
        yield rt, calls, client, group(client).get_command('ask').callback
    finally:
        await client.close()


@pytest.mark.parametrize('left,right', PIECES)
async def test_preview_delivery_and_next_request(config_factory, monkeypatch, left, right):
    clock = count(100, 5)
    monkeypatch.setattr(discord_bot, 'time', SimpleNamespace(monotonic=clock.__next__))
    body = left + right
    events = [delta({'content': left}), delta({'content': right}, 'stop')]
    async with session(config_factory, stream=[sse(events), answer('完成。')]) as (rt, calls, _, ask):
        rt.history.add(KEY, '舊問題', PREVIOUS)
        event = interaction()
        await ask(event, '你怎麼看？', web='off', public=False)
        edits = event.edit_original_response.await_args_list
        preview = '**Forest 正在回答…**\n'
        assert [c.kwargs['content'] for c in edits] == [preview + left, preview + body, HEADER + '\n' + body]
        assert len(calls) == 1 and rt.history.get(KEY)[-1].content == body
        await ask(interaction(), '繼續說。', web='off', public=False)
        assert len(calls) == 2 and rt.quota.counts(303) == (2, 2)
        assert [m['content'] for m in calls[1][1]['messages']
                if m['role'] == 'assistant'] == [PREVIOUS, body]


@pytest.mark.parametrize('ordinary', [False, True])
async def test_pages_with_astral_characters_and_blank_lines(config_factory, ordinary):
    async with session(config_factory, stream=[answer(PAGES)]) as (rt, calls, client, ask):
        if ordinary:
            client._connection.user = SimpleNamespace(id=999)
            msg = Message()
            await client.on_message(msg)
            check_pages(msg.original.edit, msg.channel.send)
            assert msg.reply.await_args.kwargs['mention_author'] is False
        else:
            event = interaction()
            await ask(event, '再說一點。', web='off', public=False)
            check_pages(event.edit_original_response, event.followup.send)
            assert all(c.kwargs['ephemeral'] for c in event.followup.send.await_args_list)
        assert len(calls) == 1
        assert rt.history.get((101, 202, 303, not ordinary))[-1].content == PAGES


@pytest.mark.parametrize('value', ['\n  請不要儲存!!! 💦\n\n', RAW_JSON, ' \t\n'])
async def test_unified_keeps_body_separate_from_sources(config_factory, value):
    async with session(config_factory, text=value, metadata={'searchContentList': [SOURCE]}) as (rt, calls, _, ask):
        event = interaction()
        await ask(event, '你怎麼看？', public=False, web='on', json_output=value == RAW_JSON)
        assert [route for route, _ in calls] == ['chat-with-ai']
        assert rt.quota.counts(303) == (1, 1)
        response = event.edit_original_response.await_args.kwargs
        if not value.strip():
            assert not rt.history.items and 'attachments' not in response
            return
        assert rt.history.get(KEY)[-1].content == value
        if value == RAW_JSON:
            result, sources = response['attachments']
            assert result.filename == 'answer.json' and result.fp.getvalue() == value.encode()
            assert sources.filename == 'search-sources.json'
            assert json.load(sources.fp)['urls'] == [SOURCE]
        else:
            assert response['content'] == HEADER + '\n' + value + '\n\n供應商搜尋來源\n<' + SOURCE + '>'


async def test_table_layout_only_affects_display(config_factory):
    async with session(config_factory, stream=[answer(TABLE)], discord_table_format=True) as (rt, calls, _, ask):
        event = interaction()
        await ask(event, '給我一個例子。', web='off', public=False)
        shown = event.edit_original_response.await_args.kwargs['content']
        assert shown == HEADER + '\n- 原稿: 對不起對不起\n  - 語氣: !!!! 💦💦\n\n'
        assert rt.history.get(KEY)[-1].content == TABLE and len(calls) == 1


@pytest.mark.parametrize('scheme', ['https', 'HTTPS', 'hTtP'])
async def test_literal_url_survives_locale_and_name_conversion(config_factory, scheme):
    url = f'{scheme}://example.org/软件/代號?sample=!!!!💦'
    raw = '代號在频道里，软件。 ' + url
    expected = 'Forest在頻道裡，軟體。 ' + url
    async with session(config_factory, stream=[answer(raw)], output_locale='zh-TW',
                       output_terms=(('代號', 'Forest'),)) as (rt, calls, _, ask):
        event = interaction()
        await ask(event, '說明一下。', web='off', public=False)
        assert event.edit_original_response.await_args.kwargs['content'] == HEADER + '\n' + expected
        assert rt.history.get(KEY)[-1].content == expected and len(calls) == 1


@pytest.mark.parametrize('separator,ticks,inside', [
    ('\n', 1, 0), ('\r\n', 1, 0), ('\r', 1, 0), ('\u2028', 1, 0),
    ('\n', 1, 2), ('\n', 2, 3), ('\n', 2, 1),
])
async def test_multiline_inline_code_uses_complete_attachment(config_factory, separator, ticks, inside):
    # A different length of backtick run is data within an inline code span.
    marker = chr(96) * ticks
    value = marker + 'a' * 1000 + chr(96) * inside + separator + '软件 代號 💦!!!!' + 'b' * 1000 + marker
    async with session(config_factory, stream=[answer(value)], output_locale='zh-TW',
                       output_terms=(('代號', 'Forest'),)) as (rt, calls, _, ask):
        event = interaction()
        await ask(event, '請舉例。', web='off', public=False)
        response = event.edit_original_response.await_args.kwargs
        assert 'attachments' in response
        file, = response['attachments']
        assert file.filename == 'answer.txt' and file.fp.getvalue() == value.encode()
        assert rt.history.get(KEY)[-1].content == value and len(calls) == 1


async def test_long_line_delivered_in_full_without_history(config_factory):
    value = LINE + '💦💦💦!!!!\n'
    async with session(config_factory, stream=[answer(value)], history_enabled=False) as (rt, calls, _, ask):
        event = interaction()
        await ask(event, '談談這件事。', web='off', public=False)
        file, = event.edit_original_response.await_args.kwargs['attachments']
        assert file.filename == 'answer.txt' and file.fp.getvalue() == value.encode()
        assert len(calls) == 1 and not rt.history.items
