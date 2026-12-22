"""Video routing at the message and slash boundaries, without network access."""
import json
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from botmenagerie import runtime
from botmenagerie.discord_bot import build_client
from botmenagerie.public_links import LinkResult
from link_fixtures import answer, selection
from test_access_reply import reference
from test_parity import Message, fake_discord
from test_search_modes import service
from test_slash_visibility import interaction, submit


VIDEO = 'https://youtu.be/example'
PAGE = 'https://example.org/article'
OPTIONS = dict(model='qwen3.7-flash', url_read_enabled=True, message_content_intent=True,
               reply_to_bot_enabled=True, reply_context_enabled=True, url_read_max_links=1)


def no_pages(monkeypatch, rt):
    reader = AsyncMock(side_effect=AssertionError('Unexpected read'))
    selector = AsyncMock(side_effect=AssertionError('Unexpected URL selection'))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    monkeypatch.setattr(rt.provider, 'complete_links', selector)
    return reader, selector


def check_route(rt, calls, guards, route):
    for guard in guards:
        guard.assert_not_called()
    assert [r for r, _ in calls] == ([route] if route else [])
    assert rt.usage_meter.report()['calls'] == len(calls)
    assert rt.quota.counts(303) == (len(calls), len(calls))
    if not route:
        assert rt.usage_meter.report()['questions'] == 0
        assert not rt.history.items and not rt._last
        assert not rt._active and not rt.provider._times
    elif route == 'chat-with-ai':
        prompt = calls[0][1]['promptObject']
        assert 'youtu' in prompt['prompt']
        assert prompt['settings']['webSearchSettings']['webSearch'] is False


@pytest.mark.parametrize('links', [False, True])
@pytest.mark.parametrize('source', ['mention', 'reply', 'mention-with-quote'])
@pytest.mark.parametrize('url', [VIDEO, 'https://www.youtube.com/watch?v=example'])
async def test_video_only(config_factory, monkeypatch, links, source, url):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **(OPTIONS | dict(url_read_enabled=links)))
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        assert rt.features.youtube and rt.features.auto_links is links
        reply = source == 'reply'
        msg = Message(content=('' if reply else '<@999> ') + '摘要 ' + url, mentioned=not reply)
        if reply:
            reference(msg, uid=999, bot=True, text=PAGE)
        elif source == 'mention-with-quote':
            reference(msg, text='context only')
        await bot.on_message(msg)
        assert 'result' in msg.original.edit.await_args.kwargs['content']
        check_route(rt, calls, guards, 'chat-with-ai')
        assert url in calls[0][1]['promptObject']['prompt']
    finally:
        await bot.close()


@pytest.mark.parametrize('case,error', [
    ('switch', 'disabled'), ('master', 'disabled'), ('unsupported', 'does not support'),
    ('page-first', 'separately'), ('video-first', 'separately'), ('ninth-page', 'separately'),
    ('quoted-page', 'separately'),
    ('quoted-video', 'separately'), ('page-quoted-video', 'separately'), ('hidden', 'cannot read'),
])
async def test_video_rejections(config_factory, monkeypatch, case, error):
    fake_discord(monkeypatch)
    limit = 8 if case == 'ninth-page' else 1
    rt, calls = service(config_factory, **(OPTIONS | dict(url_read_max_links=limit)),
                        youtube_enabled=case != 'switch', extra_enabled=case != 'master')
    if case == 'unsupported':
        rt.provider.capabilities = replace(rt.provider.capabilities, youtube=False)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        question = {'page-first': PAGE + ' ' + VIDEO, 'video-first': VIDEO + ' ' + PAGE,
                    'quoted-video': 'explain this', 'page-quoted-video': PAGE}.get(case, VIDEO)
        if case == 'ninth-page':
            question = ''.join(f'[影片]({VIDEO}{i})' for i in range(8)) + f'[文章]({PAGE})'
        msg = Message(content='<@999> ' + question)
        quotes = {'quoted-page': PAGE, 'quoted-video': VIDEO, 'page-quoted-video': VIDEO, 'hidden': ''}
        if case in quotes:
            reference(msg, text=quotes[case])
        await bot.on_message(msg)
        result = (msg.original.edit.await_args.kwargs['content'] if msg.original.edit.called
                  else msg.reply.await_args.args[0])
        assert error in result
        check_route(rt, calls, guards, None)
    finally:
        await bot.close()


async def test_reply_does_not_promote_a_video_from_bot_text(config_factory, monkeypatch):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **OPTIONS, stream=[answer()])
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content='explain', mentioned=False)
        reference(msg, uid=999, bot=True, text='latest ' + VIDEO)
        await bot.on_message(msg)
        assert 'Mock answer' in msg.original.edit.await_args.kwargs['content']
        check_route(rt, calls, guards, 'completions')
        assert VIDEO not in rt.history.get((101, 202, 303, False))[0].content
    finally:
        await bot.close()


@pytest.mark.parametrize('explicit', [False, True])
async def test_video_slash(config_factory, monkeypatch, explicit):
    rt, calls = service(config_factory, **OPTIONS)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        event = interaction()
        await submit(bot, event, *([('read_links', True)] if explicit else []), question=VIDEO)
        if explicit:
            event.response.defer.assert_not_awaited()
            assert event.response.send_message.await_args.kwargs['ephemeral']
            assert 'separately' in event.response.send_message.await_args.args[0]
        else:
            assert 'result' in event.edit_original_response.await_args.kwargs['content']
        check_route(rt, calls, guards, None if explicit else 'chat-with-ai')
    finally:
        await bot.close()


async def test_page_only_still_uses_one_selection_and_one_answer(config_factory, monkeypatch):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **OPTIONS, stream=[selection(), answer()])
    reader = AsyncMock(return_value=(LinkResult('example.org', 'html', 'Mock page'),))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content='<@999> read ' + PAGE)
        await bot.on_message(msg)
        reader.assert_awaited_once_with((PAGE,))
        assert 'Mock answer' in msg.original.edit.await_args.kwargs['content']
        assert [r for r, _ in calls] == ['completions', 'completions']
        assert calls[0][1]['tool_choice'] == 'auto' and 'tools' not in calls[1][1]
        assert rt.usage_meter.report()['calls'] == 2 and rt.quota.counts(303) == (1, 1)
        assert not rt.history.items
    finally:
        await bot.close()


@pytest.mark.parametrize('limit', [1, 8])
@pytest.mark.parametrize('reply', [False, True], ids=['mention', 'reply'])
@pytest.mark.parametrize('joiner', ['與', ' 與 '], ids=['adjacent', 'spaced'])
@pytest.mark.parametrize('video_first', [True, False], ids=['video-first', 'page-first'])
@pytest.mark.parametrize('video_label,page_label', [
    ('影片', '文章'), (VIDEO, '文章'), ('影片', PAGE), (VIDEO, PAGE),
], ids=['text-labels', 'video-url', 'page-url', 'both-urls'])
async def test_mixed_markdown_before_page_limit(config_factory, monkeypatch, limit, reply, joiner, video_first,
                                                video_label, page_label):
    fake_discord(monkeypatch)
    settings = OPTIONS | dict(url_read_max_links=limit, history_enabled=True, cooldown_seconds=60)
    rt, calls = service(config_factory, **settings)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        assert rt.features.youtube and rt.features.auto_links
        pair = [f'[{video_label}]({VIDEO})', f'[{page_label}]({PAGE})']
        question = '請比較 ' + joiner.join(pair if video_first else reversed(pair))
        msg = Message(content=('' if reply else '<@999> ') + question, mentioned=not reply)
        if reply:
            reference(msg, uid=999, bot=True, text='context only')
        await bot.on_message(msg)
        assert 'separately' in msg.original.edit.await_args.kwargs['content']
        check_route(rt, calls, guards, None)
    finally:
        await bot.close()


@pytest.mark.parametrize('explicit', [False, True])
async def test_mixed_markdown_slash_keeps_the_read_opt_in(config_factory, monkeypatch, explicit):
    rt, calls = service(config_factory, **OPTIONS)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        event = interaction()
        question = f'請比較 [影片]({VIDEO})與[文章]({PAGE})'
        await submit(bot, event, *([('read_links', True)] if explicit else []), question=question)
        if explicit:
            event.response.defer.assert_not_awaited()
            assert event.response.send_message.await_args.kwargs['ephemeral']
            assert 'separately' in event.response.send_message.await_args.args[0]
        else:
            assert 'result' in event.edit_original_response.await_args.kwargs['content']
            assert question in calls[0][1]['promptObject']['prompt']
        check_route(rt, calls, guards, None if explicit else 'chat-with-ai')
    finally:
        await bot.close()


@pytest.mark.parametrize('question', [
    f'[影片]({VIDEO})與[另一支](https://www.youtube.com/watch?v=example)',
    f'[{VIDEO}]({VIDEO})',
    f'[{PAGE}]({VIDEO})',
    f'[{PAGE}]({VIDEO})與[{VIDEO}](https://www.youtube.com/watch?v=example)',
    f'[影片]({VIDEO}?next={PAGE})',
    f'{VIDEO}?next={PAGE}',
    f'[影片]({VIDEO}?note=[文字]({PAGE}))',
])
async def test_only_video_targets_do_not_start_reading(config_factory, monkeypatch, question):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **OPTIONS)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content='<@999> ' + question)
        await bot.on_message(msg)
        assert 'result' in msg.original.edit.await_args.kwargs['content']
        check_route(rt, calls, guards, 'chat-with-ai')
        assert question in calls[0][1]['promptObject']['prompt']
    finally:
        await bot.close()


@pytest.mark.parametrize('limit', [1, 8])
@pytest.mark.parametrize('url_labels', [False, True])
async def test_adjacent_pages_share_targets_mask_and_reader(config_factory, monkeypatch, limit, url_labels):
    fake_discord(monkeypatch)
    first = PAGE + '_(part)?next=https://example.com/inside'
    second = 'https://example.net/other'
    selected = (2, 1) if limit == 8 else (1,)
    expected = (second, first) if limit == 8 else (first,)
    rt, calls = service(config_factory, **(OPTIONS | dict(url_read_max_links=limit)),
                        stream=[selection(selected), answer()])
    reader = AsyncMock(return_value=tuple(LinkResult('example.net' if url == second else 'example.org',
                                                    'text', 'Public text') for url in expected))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        left, right = (VIDEO, first) if url_labels else ('甲', '乙')
        msg = Message(content=f'<@999> 請讀 [{left}]({first})與[{right}]({second})')
        await bot.on_message(msg)
        reader.assert_awaited_once_with(expected)
        assert 'Mock answer' in msg.original.edit.await_args.kwargs['content']
        assert [route for route, _ in calls] == ['completions', 'completions']
        user = json.loads(calls[0][1]['messages'][1]['content'])
        marker = '[URL 2]' if limit == 8 else '[URL]'
        if url_labels:
            assert 'youtu' not in user['question'] and user['question'].count('[URL 1]') == 1
            assert user['question'].endswith(f'({marker})')
        else:
            assert user['question'] == f'請讀 [甲]([URL 1])與[乙]({marker})'
        assert user['sources'] == [dict(index=1, label='current: example.org'),
                                   dict(index=2, label='current: example.net')][:limit]
        assert 'https://' not in str(calls) and 'inside' not in str(calls)
        assert rt.usage_meter.report()['calls'] == 2 and rt.quota.counts(303) == (1, 1)
        assert not rt.history.items
    finally:
        await bot.close()


@pytest.mark.parametrize('case', ['same', 'repeat', 'quote'])
async def test_automatic_read_with_url_label(config_factory, monkeypatch, case):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **(OPTIONS | dict(url_read_max_links=8)),
                        stream=[selection(), answer()])
    reader = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Article'),))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        page = PAGE if case == 'same' else f'{PAGE}_(part)?next={VIDEO}'
        question = f'請讀取 [{page}]({page})'
        if case == 'repeat':
            question += f'與[https://example.com/other]({page})'
        if case == 'quote':
            msg = Message(content='<@999> 請讀取引用的文章')
            reference(msg, text=f'[{VIDEO}]({page})')
        else:
            msg = Message(content='<@999> ' + question)
        await bot.on_message(msg)
        reader.assert_awaited_once_with((page,))
        assert [route for route, _ in calls] == ['completions', 'completions']
        user = json.loads(calls[0][1]['messages'][1]['content'])
        origin = 'quote' if case == 'quote' else 'current'
        assert user['sources'] == [dict(index=1, label=f'{origin}: example.org')]
        assert user['question'].count('[URL 1]') == {'same': 1, 'repeat': 2, 'quote': 0}[case]
        assert 'https://' not in str(calls) and not rt.history.items
        assert rt.usage_meter.report()['calls'] == 2 and rt.quota.counts(303) == (1, 1)
    finally:
        await bot.close()
