"""Check projection without changing the set of authorized destinations."""
import json
from unittest.mock import AsyncMock

import pytest

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.providers import ProviderError
from botmenagerie.runtime import RequestError
from botmenagerie.video_sources import model_text, video_id
from link_fixtures import USER, answer
from test_search_modes import service
from test_media_projection import BARE, KEY, OLD, OTHER, TARGET, URL, quote, sheet, unpack
from test_search_decisions import request, tool


@pytest.mark.parametrize('prefix', ['', '//', 'https://'])
@pytest.mark.parametrize('tail', ['?token=abc,120000', '?numbers=17,99&v=' + OTHER])
def test_query_list_remains_inside_a_hidden_link(prefix, tail):
    url = prefix + BARE + tail
    assert model_text('before ' + url + '\nafter') == 'before …\nafter'
    assert model_text('before <' + url + '>,87000') == 'before <…>,87000'


@pytest.mark.asyncio
@pytest.mark.parametrize('name', [URL + '.txt', BARE + '.xlsx'])
@pytest.mark.parametrize('mode', ['auto', 'off', 'on'])
async def test_url_in_filename_fails_preflight(config_factory, monkeypatch, name, mode):
    note = AsyncMock(side_effect=AssertionError('No media lookup'))
    monkeypatch.setattr(runtime, 'video_notes', note)
    rt, calls = service(config_factory, stream=[])
    try:
        with pytest.raises(RequestError, match='Invalid filename'):
            await rt.ask(**USER, question='question', web=mode, files=(InputFile(name, b'content'),))
        assert not calls and not rt.history.items and rt.quota.counts(303) == (0, 0)
        report = rt.usage_meter.report()
        assert report['questions'] == report['calls'] == 0
    finally:
        await rt.close()
    note.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['search', 'video'])
@pytest.mark.parametrize('kind', ['quote', 'xlsx', 'txt'])
@pytest.mark.parametrize('prefix', ['', '//'])
async def test_amount_after_bare_id_in_serialized_data(config_factory, monkeypatch, mode, kind, prefix):
    value = 'first\n' + prefix + BARE + ',120000\nlast'
    expected = 'first\n…,120000\nlast'
    assert video_id(prefix + BARE) is None
    assert model_text(value) == expected
    question = 'verify' + (' https://youtu.be/' + TARGET if mode == 'video' else '')
    options = dict(web='on' if mode == 'search' else 'off')
    name = 'field-120000.' + kind
    if kind == 'quote':
        options['quoted_context'] = quote(value)
    else:
        raw = sheet(value) if kind == 'xlsx' else value.encode()
        options['files'] = (InputFile(name, raw),)
    note = AsyncMock(return_value='offline')
    monkeypatch.setattr(runtime, 'video_notes', note)
    rt, calls = service(config_factory, stream=[answer()])
    try:
        rt.history.add(KEY, OLD, 'previous')
        before = rt.history.get(KEY)
        await rt.ask(**USER, question=question, **options)
        assert rt.history.get(KEY) == before and rt.quota.counts(303) == (1, 1)
        report = rt.usage_meter.report()
        assert report['questions'] == report['calls'] == 1
        packed = unpack(calls, mode, note)
        assert packed['question'] == question
        if kind == 'quote':
            assert json.loads(packed['untrusted_discord_quote'])['text'] == expected
        else:
            item, = packed['untrusted_attachments']
            assert item['filename'] == name
            if kind == 'xlsx':
                assert item['xlsx'][1] == ['price', expected, '120000', None, '=2+2']
            else:
                assert item['text'] == expected
    finally:
        await rt.close()


@pytest.mark.asyncio
async def test_duplicate_local_argument_cannot_supply_a_later_search(config_factory):
    first = request(tool(name='calculator', args='{"expression":"1","expression":"716492"}'))
    second = request(tool(ident='s2'))
    rt, calls = service(config_factory, stream=[first, second], local_tools_enabled=True)
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question='compute', web='auto')
        report = rt.usage_meter.report()
        assert report['questions'] == report['calls'] == len(calls) == 1
        assert calls[0][0] == 'completions' and not rt.history.items
    finally:
        await rt.close()
