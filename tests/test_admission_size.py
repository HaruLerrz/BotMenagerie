"""A request known to be oversized locally must not consume anyone's allowance."""
import json
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import build_client
from botmenagerie.providers import InputLimitError, ProviderError
from botmenagerie.public_links import LinkResult
from botmenagerie.runtime import BusyError, RequestError
from botmenagerie.ui import validation_text
from link_fixtures import USER, answer, direct_answer, make_service
from test_parity import call, sse
from test_search_modes import service
from test_slash_visibility import group, interaction


CSV = b'"x",\n' * 7000
PLAIN = b'x' * 35000
PIC = InputFile('a.png', b'\x89PNG\r\n\x1a\nrest')
KEY = (101, 202, 303, False)


def files(data):
    return (InputFile('1.csv', data), InputFile('2.csv', data))


def check_counts(rt, calls, questions, requests):
    assert not rt._active and bool(rt._last) is bool(questions)
    assert rt.quota.counts(303) == (questions, questions)
    report = rt.usage_meter.report()
    assert report['questions'] == questions
    assert report['calls'] == len(calls) == requests


async def expect_local_refusal(rt, calls, question='read', **kwargs):
    before = rt.history.get(KEY)
    with patch.object(rt.quota, 'reserve', wraps=rt.quota.reserve) as reserve:
        with pytest.raises(RequestError) as error:
            await rt.ask(**USER, question=question, **kwargs)
        reserve.assert_not_called()
    assert 'shorten' in validation_text(error.value, 'en').lower()
    assert '縮短' in validation_text(error.value, 'zh-TW')
    assert rt.history.get(KEY) == before and not rt.provider._times
    check_counts(rt, calls, 0, 0)


async def test_csv_escapes_do_not_consume_the_only_slot(config_factory):
    rt, calls = service(config_factory, user_daily_limit=1, group_daily_limit=1, cooldown_seconds=60)
    try:
        assert len(CSV) == len(PLAIN) == 35000
        await expect_local_refusal(rt, calls, files=files(CSV), web='on')
        assert not rt.history.items
        await rt.ask(**USER, question='read', files=files(PLAIN), web='on')
        check_counts(rt, calls, 1, 1)
        assert calls[0][0] == 'chat-with-ai'
        assert calls[0][1]['promptObject']['prompt'].count(PLAIN.decode()) == 2
    finally:
        await rt.close()


@pytest.mark.parametrize('as_json', [False, True])
async def test_unified_exact_serialized_limit(config_factory, as_json):
    changes = dict(text='{"ok":true}', cooldown_seconds=60)
    options = dict(question='read', web='on', json_output=as_json)
    # Measure both JSON layers. Each quote replaces one plain character with
    # four encoded characters. Vary the question by at most two to hit the limit.
    probe, sent = service(config_factory, **changes)
    try:
        await probe.ask(**USER, **options, files=files(PLAIN))
        gap = 100_000 - len(sent[0][1]['promptObject']['prompt'])
        assert 0 < gap < len(PLAIN)
    finally:
        await probe.close()

    def request(growth):
        n, tail = divmod(growth, 3)
        pair = (InputFile('1.csv', b'"' * n + PLAIN[n:]), InputFile('2.csv', PLAIN))
        return options | dict(question='read' + 'x' * tail, files=pair)

    below, sent = service(config_factory, **changes)
    try:
        await below.ask(**USER, **request(gap - 1))
        check_counts(below, sent, 1, 1)
        assert len(sent[0][1]['promptObject']['prompt']) == 99_999
    finally:
        await below.close()

    rt, calls = service(config_factory, **changes)
    try:
        await expect_local_refusal(rt, calls, **request(gap + 1))
        await rt.ask(**USER, **request(gap))
        check_counts(rt, calls, 1, 1)
        assert len(calls[0][1]['promptObject']['prompt']) == 100_000
    finally:
        await rt.close()


@pytest.mark.parametrize('locale,action', [('en', 'shorten'), ('zh-TW', '縮短')])
async def test_discord_receives_actionable_reason(config_factory, locale, action):
    rt, calls = service(config_factory, ui_locale=locale)
    client = build_client(rt.cfg, rt)
    try:
        supplied = [NS(filename=f.name, size=len(f.data), read=AsyncMock(return_value=f.data))
                    for f in files(CSV)]
        event = interaction()
        await group(client).get_command('ask').callback(event, 'read', public=False, web='on',
                                                       attachment=supplied[0], attachment2=supplied[1])
        event.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        event.edit_original_response.assert_awaited_once()
        text = event.edit_original_response.await_args.kwargs['content']
        assert action in text.lower() and '1.csv' not in text and 'ProviderError' not in text
        check_counts(rt, calls, 0, 0)
        assert not rt.history.items
    finally:
        await client.close()


async def test_media_ignores_history_and_preflights_before_upload(config_factory):
    # Neither a large nor a small context permits a single old history pair.
    # An oversized escaped file is still rejected before uploading its companion.
    for limit in (90000, 40000):
        rt, calls = service(config_factory, context_max_chars=limit, combined_max_chars=39000)
        try:
            rt.history.add(KEY, 'older' + '"' * 30000, 'response')
            before = rt.history.get(KEY)
            await expect_local_refusal(rt, calls, files=(PIC, InputFile('a.csv', CSV)))
            await rt.ask(**USER, question='read', files=(PIC, InputFile('a.csv', PLAIN)))
            check_counts(rt, calls, 1, 2)
            assert [r for r, _ in calls] == ['assets', 'chat-with-ai']
            assert 'older' not in calls[1][1]['promptObject']['prompt']
            assert rt.history.get(KEY) == before
        finally:
            await rt.close()


async def test_first_interactive_limit(config_factory):
    rt, calls = service(config_factory)
    try:
        await expect_local_refusal(rt, calls, files=files(b'\x01' * 35000), web='off')
    finally:
        await rt.close()


async def test_first_selector_limit(config_factory, monkeypatch):
    reader = AsyncMock()
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    rt, calls = service(config_factory, model='qwen3.7-flash', url_read_enabled=True,
                        combined_max_chars=240, question_max_chars=240)
    try:
        assert rt.features.auto_links
        await expect_local_refusal(rt, calls, question='read https://example.org/ ' + '"' * 120,
                                   auto_links=True)
        reader.assert_not_called()
    finally:
        await rt.close()


@pytest.mark.parametrize('kind', ['failed', 'no-body'])
async def test_dispatched_requests_still_count(config_factory, monkeypatch, kind):
    rt, calls = service(config_factory, url_read_enabled=True, cooldown_seconds=60)
    try:
        if kind == 'failed':
            response = AsyncMock(return_value=httpx.Response(503))
            monkeypatch.setattr(rt.provider.extra.inner, 'post', response)
            with pytest.raises(ProviderError, match='503'):
                await rt.ask(**USER, question='read', web='on')
            response.assert_awaited_once()
            check_counts(rt, response.await_args_list, 1, 1)
            assert rt.usage_meter.report()['failed'] == 1
        else:
            reader = AsyncMock(return_value=(LinkResult('example.org', 'metadata_only'),))
            monkeypatch.setattr(runtime, 'read_public_links', reader)
            result = await rt.ask(**USER, question='read https://example.org/', read_links=True)
            reader.assert_awaited_once()
            assert 'No model request' in result.text
            check_counts(rt, calls, 1, 0)
        assert not rt.history.items
        with pytest.raises(BusyError, match='Cooldown'):
            await rt.ask(**USER, question='again')
    finally:
        await rt.close()


async def test_late_search_escalation_is_already_a_model_call(config_factory):
    # Ordinary chat can still escalate. Use a synthetic question ceiling to
    # exceed the 100k Unified envelope while staying within the 200k stream.
    rt, calls = service(config_factory, stream=[sse([call('web_search')])], question_max_chars=20_000)
    try:
        with pytest.raises(ProviderError, match='Unified request exceeds input limit'):
            await rt.ask(**USER, question='read' + '\x01' * 17_000)
        check_counts(rt, calls, 1, 1)
        assert calls[0][0] == 'completions' and not rt.history.items
    finally:
        await rt.close()


def sent_context(call):
    route, payload = call
    if route == 'completions':
        return sum(len(m['content'] or '') for m in payload['messages'])
    assert route == 'chat-with-ai'
    prompt = payload['promptObject']['prompt']
    start = prompt.index('[{"role":')
    # Raw conversation text plus all route instructions. JSON escaping is
    # independently bounded by the serialized prompt limit.
    return start + sum(len(m['content']) for m in json.loads(prompt[start:]))


@pytest.mark.parametrize('web', ['off', 'on'])
@pytest.mark.parametrize('as_json', [False, True])
async def test_context_includes_final_instructions(config_factory, web, as_json):
    options = dict(question='summarize', web=web, json_output=as_json, files=files(PLAIN),
                   quoted_context='{"author":"self","text":"example"}')

    def create(size):
        return service(config_factory, system_prompt='P' * size, cooldown_seconds=60,
                       text='{"ok":true}', stream=[answer('{"ok":true}')])

    probe, sent = create(128)
    try:
        await probe.ask(**USER, **options)
        assert probe.cfg.context_max_chars == 90_000
        size = 128 + 90_000 - sent_context(sent[0])
        assert 0 < size < 65536
    finally:
        await probe.close()

    for delta in (-1, 0, 1):
        rt, calls = create(size + delta)
        try:
            if delta > 0:
                with patch.object(rt.quota, 'reserve', wraps=rt.quota.reserve) as reserve:
                    with pytest.raises(RequestError, match='context limit'):
                        await rt.ask(**USER, **options)
                    reserve.assert_not_called()
                check_counts(rt, calls, 0, 0)
                assert not rt.history.items and not rt.provider._times
                await rt.ask(**USER, question='ok', web=web)
            else:
                await rt.ask(**USER, **options)
                assert sent_context(calls[0]) == 90_000 + delta
            check_counts(rt, calls, 1, 1)
        finally:
            await rt.close()

    for delta in (0, 1):
        rt, calls = create(size - 100)
        try:
            rt.history.add(KEY, 'p' * (95 + delta), 'prior')
            await rt.ask(**USER, **options)
            check_counts(rt, calls, 1, 1)
            assert sent_context(calls[0]) == 89_900 and 'prior' not in str(calls[0])
            assert [m.content for m in rt.history.get(KEY)] == ['p' * (95 + delta), 'prior']
        finally:
            await rt.close()


@pytest.mark.parametrize('tools', [True, False])
async def test_interactive_envelope(config_factory, tools):
    options = dict(question='read', web='auto' if tools else 'off', json_output=True)

    def create(growth=0):
        # Exercise the encoded envelope on ordinary chat, where tools are still
        # available. Each control character adds five and each quote one.
        controls, quotes = divmod(growth, 5)
        system = '\x01' * controls + '"' * quotes + 'P' * (35_000 - controls - quotes)
        assert len(system) == 35_000
        return service(config_factory, stream=[answer('{"ok":true}')], local_tools_enabled=tools,
                       system_prompt=system)

    probe, sent = create()
    try:
        await probe.ask(**USER, **options)
        gap = 200_000 - len(json.dumps(sent[0][1], ensure_ascii=False))
        assert 0 < gap < 35_000 * 5
    finally:
        await probe.close()

    for delta in (-1, 0, 1):
        rt, calls = create(gap + delta)
        try:
            if delta > 0:
                await expect_local_refusal(rt, calls, **options)
                continue
            await rt.ask(**USER, **options)
            check_counts(rt, calls, 1, 1)
            route, payload = calls[0]
            assert route == 'completions'
            assert len(json.dumps(payload, ensure_ascii=False)) == 200_000 + delta
            if tools:
                assert 'web_search' in [t['function']['name'] for t in payload['tools']]
                assert payload['parallel_tool_calls'] is False
            else:
                assert payload['response_format'] == {'type': 'json_object'}
        finally:
            await rt.close()


@pytest.mark.parametrize('field', ['combined_max_chars', 'context_max_chars'])
async def test_selection_limits(config_factory, monkeypatch, field):
    reader = AsyncMock()
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    question = 'read https://example.org/ ' + '"' * 1300
    options = dict(question=question, auto_links=True)

    def create(**limits):
        return service(config_factory, model='qwen3.7-flash', url_read_enabled=True,
                       system_prompt='example', question_max_chars=len(question),
                       stream=[answer()], **limits)

    def measure(payload):
        messages = payload['messages']
        assert payload['tools'][0]['function']['name'] == 'read_public_links'
        assert payload['parallel_tool_calls'] is False
        assert len(json.dumps(payload, ensure_ascii=False)) < 100_000
        if field == 'combined_max_chars':
            return len(messages[1]['content'])
        return len(json.dumps(messages, ensure_ascii=False))

    probe, sent = create()
    try:
        await probe.ask(**USER, **options)
        bound = measure(sent[0][1])
    finally:
        await probe.close()
    for delta in (-1, 0, 1):
        limits = dict(combined_max_chars=3000)
        limits[field] = bound - delta
        rt, calls = create(**limits)
        try:
            assert len(question) <= rt.cfg.combined_max_chars <= rt.cfg.context_max_chars
            if delta > 0:
                await expect_local_refusal(rt, calls, **options)
                await rt.ask(**USER, question='read https://example.org/', auto_links=True)
            else:
                await rt.ask(**USER, **options)
                assert measure(calls[0][1]) == bound
            check_counts(rt, calls, 1, 1)
            reader.assert_not_called()
        finally:
            await rt.close()


@pytest.mark.parametrize('followup', ['search', 'tool', 'repair'])
async def test_late_context_is_checked_without_refunding_the_first_call(config_factory, followup):
    options = dict(question='ask', web='auto', json_output=followup == 'repair')

    def create(size):
        if followup == 'search':
            stream = [sse([call('web_search')])]
        elif followup == 'tool':
            stream = [sse([call('calculator', '{"expression":"3+4"}')]), answer()]
        else:
            stream = [answer('x' * 500), answer('{"ok":true}')]
        return service(config_factory, stream=stream, local_tools_enabled=True, system_prompt='P' * size,
                       combined_max_chars=5_000, context_max_chars=5_000)

    probe, sent = create(128)
    try:
        await probe.ask(**USER, **options)
        assert sent_context(sent[1]) > sent_context(sent[0])
        size = 128 + 5_000 - sent_context(sent[1])
    finally:
        await probe.close()
    for delta in (-1, 0, 1):
        rt, calls = create(size + delta)
        try:
            if delta > 0:
                with pytest.raises(InputLimitError):
                    await rt.ask(**USER, **options)
                check_counts(rt, calls, 1, 1)
                assert not rt.history.items
            else:
                await rt.ask(**USER, **options)
                check_counts(rt, calls, 1, 2)
                assert sent_context(calls[1]) == 5_000 + delta
        finally:
            await rt.close()

    if followup != 'repair':  # JSON repair never includes conversation history.
        rt, calls = create(size - 100)
        try:
            rt.history.add(KEY, 'x' * 96, 'prior')
            await rt.ask(**USER, **options)
            check_counts(rt, calls, 1, 2)
            assert 'prior' in str(calls[0]) and 'prior' not in str(calls[1])
            assert sent_context(calls[1]) == 4_900
        finally:
            await rt.close()


@pytest.mark.parametrize('n,combined,context', [
    (210, 240, 90000), (5970, 6000, 90000), (210, 400, 90000),
    (210, 1024, 1100), (210, 512, 795), (210, 512, 784),
])
async def test_explicit_read_includes_static_cost_before_reservation(
        config_factory, monkeypatch, n, combined, context):
    rt, calls = make_service(config_factory, answer('Not selected'), system_prompt='P' * 167,
                             question_max_chars=combined, combined_max_chars=combined,
                             context_max_chars=context, cooldown_seconds=60,
                             user_daily_limit=1, group_daily_limit=1)
    reader = AsyncMock(return_value=(LinkResult('example.org', 'html', 'Hello'),))
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    try:
        await expect_local_refusal(rt, calls, question='read ' + 'x' * n + ' https://example.org/',
                                   read_links=True)
        reader.assert_not_called()
        assert not rt.history.items
        # The selector has its own budget. With the same limits, the next
        # request can still use it and the full daily allowance.
        await rt.ask(**USER, question='check https://example.org/', auto_links=True)
        reader.assert_not_called()
        check_counts(rt, calls, 1, 1)
        assert calls[0]['tools'][0]['function']['name'] == 'read_public_links'
    finally:
        await rt.close()


@pytest.mark.parametrize('field', ['combined_max_chars', 'context_max_chars'])
@pytest.mark.parametrize('delta', [-1, 0, 1])
@pytest.mark.parametrize('stage', ['fixed', 'body'])
async def test_explicit_read_boundaries(config_factory, monkeypatch, field, delta, stage):
    question = 'read ' + 'x' * 210 + ' https://example.org/'
    results = (LinkResult('example.org', 'html', 'Hello'),)
    reader = AsyncMock(return_value=results)
    monkeypatch.setattr(runtime, 'read_public_links', reader)
    rt, calls = make_service(config_factory, direct_answer, system_prompt='P' * 167,
                             question_max_chars=len(question), combined_max_chars=1024,
                             cooldown_seconds=60, user_daily_limit=1, group_daily_limit=1)
    try:
        # Independent wire shape: no assumed status, host, facts or body before fetch.
        system = rt.cfg.system_prompt + runtime.capability_context(
            rt.cfg, rt.features, advanced=False, use_web=False, remote_count=0,
            local_text='', auto_tool=False, json_output=False, read_links=True)
        masked = runtime.link_candidates(question, '', 1)[2]
        pages = results if stage == 'body' else ()
        prompt = json.dumps({'question': masked, 'untrusted_page_report': runtime.link_report(pages)[0]},
                            ensure_ascii=False)
        facts = runtime.retrieval_facts(pages, (1,) if pages else ())
        instructions = runtime.LinkReading(facts, '').instructions(system)
        size = len(prompt) + (len(instructions) if field == 'context_max_chars' else 0)
        rt.cfg = replace(rt.cfg, **{field: size + delta})
        if stage == 'fixed' and delta < 0:
            await expect_local_refusal(rt, calls, question=question, read_links=True)
            reader.assert_not_called()
        else:
            await rt.ask(**USER, question=question, read_links=True)
            reader.assert_awaited_once_with(('https://example.org/',))
            sent = stage == 'body' and delta >= 0
            check_counts(rt, calls, 1, int(sent))
            if sent:
                assert [item['content'] for item in calls[0]['messages']] == [instructions, prompt]
        assert not rt.history.items
    finally:
        await rt.close()
