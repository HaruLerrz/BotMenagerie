"""Video routing at the message and slash boundaries, without network access."""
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
        assert not rt.history.items and not rt._last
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
    ('page-first', 'separately'), ('video-first', 'separately'), ('quoted-page', 'separately'),
    ('quoted-video', 'separately'), ('page-quoted-video', 'separately'), ('hidden', 'cannot read'),
])
async def test_video_rejections(config_factory, monkeypatch, case, error):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **OPTIONS, youtube_enabled=case != 'switch',
                        extra_enabled=case != 'master')
    if case == 'unsupported':
        rt.provider.capabilities = replace(rt.provider.capabilities, youtube=False)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        question = {'page-first': PAGE + ' ' + VIDEO, 'video-first': VIDEO + ' ' + PAGE,
                    'quoted-video': 'explain this', 'page-quoted-video': PAGE}.get(case, VIDEO)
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
