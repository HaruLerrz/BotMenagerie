"""Video routing at the message and slash boundaries, without network access."""
import json
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from botmenagerie import runtime
from botmenagerie.discord_bot import build_client
from botmenagerie.public_links import LinkResult, link_candidates
from link_fixtures import USER, answer, selection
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
        prompt = calls[0][1]['promptObject']['prompt']
        expected = question.replace(f'[{VIDEO}](', '[…](')
        assert expected in prompt and f'[{VIDEO}](' not in prompt
        assert prompt.count(VIDEO) == expected.count(VIDEO)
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


@pytest.mark.parametrize('limit', [1, 8])
@pytest.mark.parametrize('entry', ['slash', 'mention', 'reply'])
@pytest.mark.parametrize('separator', ['與', '：', ' 與 ', '，'], ids=['word', 'colon', 'space', 'comma'])
@pytest.mark.parametrize('first', ['article', 'video'])
async def test_bare_before_markdown(config_factory, monkeypatch, limit, entry, separator, first):
    if entry != 'slash':
        fake_discord(monkeypatch)
    # A misrouted selector must choose a real index. Otherwise the first
    # completion belongs to the independent, valid request below.
    def responses():
        if selector.await_count:
            yield selection((1,))
        yield answer()

    settings = OPTIONS | dict(url_read_max_links=limit, history_enabled=True, cooldown_seconds=60)
    rt, calls = service(config_factory, stream=responses(), **settings)
    reader = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Example article'),))
    selector = AsyncMock(wraps=rt.provider.complete_links)
    upload = AsyncMock(wraps=rt.provider._upload)
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    monkeypatch.setattr(rt.provider, 'complete_links', selector)
    monkeypatch.setattr(rt.provider, '_upload', upload)
    bot = build_client(rt.cfg, rt)
    try:
        assert rt.features.auto_links and rt.features.youtube
        parts = (PAGE, f'[影片]({VIDEO})') if first == 'article' else (VIDEO, f'[文章]({PAGE})')
        question = '請比較 ' + separator.join(parts)
        if entry == 'slash':
            event = interaction()
            await submit(bot, event, ('read_links', True), question=question)
        else:
            reply = entry == 'reply'
            msg = Message(content=question if reply else '<@999> ' + question, mentioned=not reply)
            if reply:
                reference(msg, uid=999, bot=True, text='context only')
            await bot.on_message(msg)
        check_route(rt, calls, (reader, selector, upload), None)
        if entry == 'slash':
            event.response.defer.assert_not_awaited()
            assert event.response.send_message.await_args.kwargs['ephemeral']
            notice = event.response.send_message.await_args.args[0]
        else:
            notice = msg.original.edit.await_args.kwargs['content']
        assert 'separately' in notice and 'https://' not in notice
        await rt.ask(**USER, question='ordinary question', web='off')
        check_route(rt, calls, (reader, selector, upload), 'completions')
        assert not rt._active and rt.usage_meter.report()['questions'] == 1
    finally:
        await bot.close()


@pytest.mark.parametrize('limit', [1, 8])
async def test_destination_boundary_with_an_inline_label(config_factory, monkeypatch, limit):
    fake_discord(monkeypatch)
    bare = PAGE + '/研究(上)?filters[0]=學習&note=[片段](' + VIDEO + ')&next=' + VIDEO
    other = 'https://example.net/參與'
    urls = (bare, other)[:limit]
    decisions = tuple(range(1, len(urls) + 1))
    rt, calls = service(config_factory, stream=[selection(decisions), answer()],
                        **(OPTIONS | dict(url_read_max_links=limit)))
    reader = AsyncMock(return_value=tuple(LinkResult('example.org', 'text', 'Article') for _ in urls))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        await bot.on_message(Message(content=f'<@999> {bare}：[{VIDEO}]({other}) {other}'))
        reader.assert_awaited_once_with(urls)
        assert len(calls) == 2 and not rt.history.items
        masked = json.loads(calls[0][1]['messages'][1]['content'])
        assert len(masked['sources']) == len(urls)
        assert masked['question'].count('[URL 1]') == 1
        assert masked['question'].count('[URL 2]') == (2 if limit == 8 else 0)
        assert all(token not in str(calls) for token in ('https://', '研究', '參與', 'youtu', 'filters'))
    finally:
        await bot.close()


@pytest.mark.parametrize('use_reader', [True, False])
async def test_unclear_word_between_pages_only_blocks_reading(config_factory, monkeypatch, use_reader):
    rt, calls = service(config_factory, stream=[answer()], **OPTIONS)
    guards = no_pages(monkeypatch, rt)
    bot = build_client(rt.cfg, rt)
    try:
        question = f'摘要 {PAGE}/參與[摘要](https://example.net/第二頁)'
        event = interaction()
        await submit(bot, event, ('read_links', use_reader), question=question)
        check_route(rt, calls, guards, None if use_reader else 'completions')
        if use_reader:
            assert 'separately' in event.response.send_message.await_args.args[0]
        else:
            assert question in calls[0][1]['messages'][-1]['content']
    finally:
        await bot.close()


@pytest.mark.parametrize('tail', ['label', 'destination', 'complete'])
async def test_truncated_reference_cannot_expose_a_label(config_factory, monkeypatch, tail):
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, stream=[selection(), answer()],
                        **(OPTIONS | dict(url_read_max_links=8)))
    reader = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Article'),))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content='<@999> 請讀取引用的文章')
        shown = 'https://example.net/display'
        label = f'[{shown} visible label]'
        # The quoted message ends at character 2,000. Keep the complete
        # first link and never read a label whose target has been cut off.
        if tail == 'complete':
            contents = f'{label}({PAGE}) ' + 'x' * 2000
        else:
            prefix = PAGE + '\n'
            cut = f'[{shown} visible' if tail == 'label' else f'{label}(https://example.org/c'
            rest = ' label](https://example.org/cut)' if tail == 'label' else 'ut)'
            contents = prefix + 'p' * (1999 - len(prefix + cut)) + ' ' + cut + rest
        reference(msg, text=contents)
        await bot.on_message(msg)
        reader.assert_awaited_once_with((PAGE,))
        assert len(calls) == 2 and 'example.net' not in str(calls)
        assert len(json.loads(calls[0][1]['messages'][1]['content'])['sources']) == 1
    finally:
        await bot.close()


def test_query_value_at_end_of_bare_target():
    url = f'{PAGE}/參與(上)?item[0]=[資料]({VIDEO})'
    urls, labels, masked = link_candidates(f'讀 {url} {url}', '', 8)
    assert urls == (url,) and labels == ('current: example.org',)
    assert masked == '讀 [URL 1] [URL 1]'


@pytest.mark.parametrize('cut', [1000, 2000])
@pytest.mark.parametrize('gap', ['與', '，', ' '])
@pytest.mark.parametrize('label', ['乙', '延伸 閱讀'])
@pytest.mark.parametrize('question,first', [
    ('請比較 ' + VIDEO, PAGE), ('請比較 ' + PAGE, VIDEO), ('請讀第一篇', PAGE),
])
async def test_closed_link_before_truncated_reference(config_factory, monkeypatch, cut, gap, label, question, first):
    from botmenagerie.routing import quote_payload

    fragment = f'[甲]({first}){gap}[{label}](https://example.net/'
    quote = '文' * (cut - len(fragment) - 1) + ' ' + fragment + 'news) 文章說明'
    if cut == 1000:
        quote += ' "a",' * 198
        assert len(quote) == 2000

    fake_discord(monkeypatch)
    mixed = first == VIDEO or VIDEO in question
    settings = OPTIONS | dict(history_enabled=True, cooldown_seconds=60, url_read_max_links=1 if mixed else 8)
    rt, calls = service(config_factory, stream=[selection(), answer()], **settings)
    reader = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Article'),))
    selector = AsyncMock(wraps=rt.provider.complete_links)
    upload = AsyncMock(wraps=rt.provider._upload)
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    monkeypatch.setattr(rt.provider, 'complete_links', selector)
    monkeypatch.setattr(rt.provider, '_upload', upload)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content='<@999> ' + question)
        reference(msg, text=quote)
        payload = json.loads(quote_payload(msg, msg.reference.resolved))
        assert payload['truncated'] and len(payload['text']) == cut and payload['text'].endswith(fragment)
        await bot.on_message(msg)
        if mixed:
            check_route(rt, calls, (reader, selector, upload), None)
            notice = msg.original.edit.await_args.kwargs['content']
            assert 'separately' in notice and 'https://' not in notice
            await bot.on_message(Message(content='<@999> read ' + PAGE))

        reader.assert_awaited_once_with((PAGE,))
        selector.assert_awaited_once()
        upload.assert_not_called()
        assert [route for route, _ in calls] == ['completions', 'completions']
        user = json.loads(calls[0][1]['messages'][1]['content'])
        source = 'current' if mixed else 'quote'
        assert user['sources'] == [dict(index=1, label=f'{source}: example.org')]
        assert 'https://' not in str(calls) and 'example.net' not in str(calls)
        assert rt.quota.counts(303) == (1, 1) and rt.usage_meter.report()['questions'] == 1
        assert not rt._active and not rt.history.items
    finally:
        await bot.close()


def test_quote_closure_ignores_display_text_and_query_parentheses():
    from botmenagerie.public_links import quoted_link_prefix

    first = PAGE + '/中文(上)?next=' + VIDEO
    second = 'https://example.net/a(b(c))'
    left = f'[第一 篇]({first})'
    right = f'[{VIDEO} 延伸 閱讀]({second})'

    def targets(text):
        return link_candidates('read', quoted_link_prefix(text), 8)[0]

    for cut in range(len(right)):
        assert targets(left + '與' + right[:cut]) == (first,)
    assert targets(left + '與' + right) == (first, second)
    # Neither a query's closing parenthesis nor a nested link closes the outer token.
    query = f'{PAGE}?note=[甲]({VIDEO})'
    assert targets(left + ' ' + query + '&text=part') == (first,)
    assert targets(left + ' ' + query + ' [乙](https://cut') == (first, query)
    assert targets(left + f'與[乙]({query}') == (first,)
    assert targets(left + f'與[標籤 [丙]({VIDEO})') == (first,)
