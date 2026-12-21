"""A request known to be oversized locally must not consume anyone's allowance."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import build_client
from botmenagerie.providers import ProviderError
from botmenagerie.public_links import LinkResult
from botmenagerie.runtime import BusyError, RequestError
from botmenagerie.ui import validation_text
from link_fixtures import USER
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
    # Measure the prompt actually sent; one additional double quote in the
    # same-size attachment adds exactly one character to the JSON encoding.
    probe, sent = service(config_factory, **changes)
    try:
        await probe.ask(**USER, **options, files=files(PLAIN))
        gap = 100_000 - len(sent[0][1]['promptObject']['prompt'])
        assert 0 < gap < len(PLAIN)
    finally:
        await probe.close()

    def pair(n):
        return (InputFile('1.csv', b'"' * n + PLAIN[n:]), InputFile('2.csv', PLAIN))

    rt, calls = service(config_factory, **changes)
    try:
        await expect_local_refusal(rt, calls, **options, files=pair(gap + 1))
        await rt.ask(**USER, **options, files=pair(gap))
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


async def test_check_follows_history_trim_and_precedes_upload(config_factory):
    # With room in the context, the encoded history puts the prompt over
    # 100,000. With a smaller context, the oldest *pair* must be removed first.
    for limit in (90000, 40000):
        rt, calls = service(config_factory, context_max_chars=limit, combined_max_chars=39000)
        try:
            rt.history.add(KEY, 'older' + '"' * 30000, 'response')
            batch = (PIC, InputFile('a.csv', CSV))
            if limit == 90000:
                await expect_local_refusal(rt, calls, files=batch)
                assert len(rt.history.get(KEY)) == 2
            else:
                await rt.ask(**USER, question='read', files=batch)
                check_counts(rt, calls, 1, 2)
                assert [r for r, _ in calls] == ['assets', 'chat-with-ai']
                assert 'older' not in calls[1][1]['promptObject']['prompt']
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
    rt, calls = service(config_factory, stream=[sse([call('web_search')])])
    try:
        with pytest.raises(ProviderError, match='Unified request exceeds input limit'):
            await rt.ask(**USER, question='read', files=files(CSV))
        check_counts(rt, calls, 1, 1)
        assert calls[0][0] == 'completions' and not rt.history.items
    finally:
        await rt.close()
