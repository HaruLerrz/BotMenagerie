"""Effective routes are the intersection of settings and executable capabilities."""
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import build_client
from botmenagerie.providers import Capabilities, Reply
from botmenagerie.public_links import LinkResult
from botmenagerie.runtime import Quota, Runtime, RequestError
from link_fixtures import USER, answer, direct_answer, make_service, selection
from test_access_reply import reference
from test_parity import FakeProvider, Message, call, fake_discord, sse

URL = 'https://example.org/article'


@pytest.mark.parametrize('switch', ['extra_enabled', 'url_read_enabled'])
async def test_disabled_reader_does_not_block_ordinary_requests(config_factory, switch, monkeypatch):
    rt, sent = make_service(config_factory, answer(), **{switch: False})
    fetch = AsyncMock()
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    try:
        with pytest.raises(RequestError):
            await rt.ask(**USER, question=URL, read_links=True)
        assert not sent and rt.quota.counts(303) == (0, 0)
        assert (await rt.ask(**USER, question='hello', auto_links=True)).text == 'Mock answer'
        assert len(sent) == 1 and rt.history.items
        fetch.assert_not_awaited()
    finally:
        await rt.close()


async def test_extra_off_leaves_local_tools_history_json(config_factory, monkeypatch):
    rt, sent = make_service(config_factory, sse([call('current_time')]), answer('{"ok":true}'),
                            extra_enabled=False, local_tools_enabled=True)
    fetch = AsyncMock()
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    try:
        for options in (dict(web='on'), dict(read_links=True), dict(files=(InputFile('note.txt', b'x'),))):
            with pytest.raises(RequestError):
                await rt.ask(**USER, question=URL, **options)
        with pytest.raises(RequestError):
            await rt.ask(**USER, question='https://youtu.be/example', web='off')
        assert rt.quota.counts(303) == (0, 0) and not sent
        result = await rt.ask(**USER, question='time', json_output=True)
        assert result.text == '{"ok":true}' and len(sent) == 2
        assert {t['function']['name'] for t in sent[0]['tools']} == {'current_time', 'calculator'}
        assert rt.history.get((101, 202, 303, False))[-1].content == result.text
        fetch.assert_not_awaited()
    finally:
        await rt.close()


@pytest.mark.parametrize('explicit', [True, False])
async def test_link_reading_independent_of_search_and_calculator(config_factory, monkeypatch, explicit):
    responses = [direct_answer()] if explicit else [selection(), answer()]
    rt, sent = make_service(config_factory, *responses, search_enabled=False,
                            auto_search_tool_enabled=False, local_tools_enabled=False,
                            system_prompt='example-role-should-not-select')
    fetch = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Example text.'),))
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    try:
        rt.history.add((101, 202, 303, False), 'https://example.org/old', 'old question')
        reply = await rt.ask(**USER, question='read ' + URL, read_links=explicit, auto_links=not explicit,
                             web='off')
        fetch.assert_awaited_once_with((URL,))
        assert 'Mock answer' in reply.text and len(sent) == len(responses)
        if not explicit:
            assert 'example-role-should-not-select' not in str(sent[0])
            assert [item['function']['name'] for item in sent[0]['tools']] == ['read_public_links']
        assert 'old question' not in str(sent) and 'tools' not in sent[-1]
        assert [m.content for m in rt.history.get((101, 202, 303, False))] == ['https://example.org/old', 'old question']
    finally:
        await rt.close()


async def test_missing_text_entrypoint_does_not_fetch_or_reserve(config, monkeypatch):
    cfg = replace(config, url_read_enabled=True)
    fetch = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Text'),))
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    provider = FakeProvider()
    provider.complete = None
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    try:
        with pytest.raises(RequestError):
            await rt.ask(**USER, question=URL, read_links=True)
        fetch.assert_not_awaited()
        assert rt.quota.counts(303) == (0, 0)
    finally:
        await rt.close()


async def test_no_tool_round_no_selector_even_if_adapter_advertises_one(config):
    cfg = replace(config, url_read_enabled=True, tool_max_rounds=0)
    provider = FakeProvider()
    provider.capabilities = Capabilities(link_tool=True)
    provider.complete_links = AsyncMock(return_value=Reply('unexpected'))
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    try:
        reply = await rt.ask(**USER, question=URL, auto_links=True)
        assert 'read_links=true' in reply.text and rt.quota.counts(303) == (0, 0)
        provider.complete_links.assert_not_awaited()
    finally:
        await rt.close()


async def test_current_direct_mention_does_not_require_or_read_disabled_quote(config_factory, monkeypatch):
    fake_discord(monkeypatch)
    rt, sent = make_service(config_factory, selection(), answer(), reply_context_enabled=False)
    fetch = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Example text.'),))
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    bot = build_client(rt.cfg, rt)
    try:
        message = Message(content='<@999> please read ' + URL)
        reference(message, text='https://example.org/ignored')
        message.reference.resolved = None
        await bot.on_message(message)
        message.channel.fetch_message.assert_not_awaited()
        fetch.assert_awaited_once_with((URL,))
        assert len(sent) == 2 and 'ignored' not in str(sent) and not rt.history.items
    finally:
        await bot.close()


async def test_interactive_only_text_does_not_enable_direct_reader(config, monkeypatch):
    cfg = replace(config, url_read_enabled=True, cooldown_seconds=0)
    fetch = AsyncMock()
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    provider = FakeProvider()
    provider.capabilities = Capabilities(interactive_text=True, streaming=True, link_tool=True)
    provider.complete = None
    provider.complete_interactive = AsyncMock(return_value=Reply('ok'))
    provider.complete_links = AsyncMock()
    rt = Runtime(cfg, provider, quota=Quota(':memory:'))
    try:
        assert rt.features.text and rt.features.streaming and rt.features.local_files
        assert not rt.features.read_links and not rt.features.auto_links
        assert (await rt.ask(**USER, question='hello')).text == 'ok'
        with pytest.raises(RequestError):
            await rt.ask(**USER, question=URL, read_links=True)
        fetch.assert_not_awaited()
        provider.complete_links.assert_not_awaited()
        provider.complete_interactive.assert_awaited_once()
        assert rt.quota.counts(303) == (1, 1)
    finally:
        await rt.close()
