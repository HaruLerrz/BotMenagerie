"""Search routes and evidence. No model-generated link is provider metadata."""
import json
from dataclasses import replace

import httpx
import pytest

from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import render_reply
from botmenagerie.onemin import OneminAdapter
from botmenagerie.providers import ProviderError
from botmenagerie.runtime import Quota, RequestError, Runtime
from botmenagerie.web_evidence import web_requested
from link_fixtures import USER, answer
from test_parity import FakeProvider, call, delta, sse


def service(config_factory, *, stream=(), text='result', metadata=None, **changes):
    calls = []
    responses = iter(stream)

    def respond(request):
        route = request.url.path.split('/')[-1]
        calls.append((route, None if route == 'assets' else json.loads(request.content)))
        if route == 'assets':
            return httpx.Response(200, json={'key': 'image-ref'})
        if route == 'chat-with-ai':
            info = dict(resultObject=[text], promptObject=metadata or {})
            return httpx.Response(200, json=dict(aiRecord=dict(status='SUCCESS', aiRecordDetail=info)))
        assert route == 'completions'
        return next(responses)

    def client():
        return httpx.AsyncClient(base_url='https://example.invalid/', transport=httpx.MockTransport(respond))

    cfg = config_factory('onemin', **(dict(onemin_interactive_enabled=True, tool_max_rounds=2,
                                           auto_search_tool_enabled=True) | changes))
    return Runtime(cfg, OneminAdapter(cfg, client=client(), extra_client=client()), quota=Quota(':memory:')), calls


@pytest.mark.parametrize('mode,question,route,tool', [
    ('auto', '解釋現行程式的變數', 'completions', True),
    ('auto', '請查現行版本', 'chat-with-ai', False),
    ('off', '請查現行版本', 'completions', False),
    ('on', 'ordinary', 'chat-with-ai', False),
])
async def test_search_mode(config_factory, mode, question, route, tool):
    rt, calls = service(config_factory, stream=[answer()])
    try:
        await rt.ask(**USER, web=mode, question=question)
        assert [name for name, _ in calls] == [route]
        assert web_requested(mode, question) == (route == 'chat-with-ai')
        names = {t['function']['name'] for t in calls[0][1].get('tools', [])}
        assert ('web_search' in names) == tool
    finally:
        await rt.close()


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
@pytest.mark.parametrize('as_json', [False, True])
@pytest.mark.parametrize('metadata,status,zh,en', [
    ({'searchContentList': []}, 'empty', '查無結果', 'no results'),
    ({}, 'missing', '缺少', 'missing'),
    ({'searchContentList': {}}, 'unexpected_type', '異常', 'unexpected'),
    ({'searchContentList': [{}]}, 'entries_without_urls', '沒有可用網址', 'no usable URLs'),
    ({'searchContentList': ['https://example.org/real']}, 'urls_present', '搜尋來源', 'search sources'),
])
async def test_search_evidence_languages(config_factory, locale, as_json, metadata, status, zh, en):
    model_text = '{"answer":"https://example.net/generated"}'
    rt, calls = service(config_factory, text=model_text, metadata=metadata, ui_locale=locale)
    try:
        reply = await rt.ask(**USER, web='on', question='example', json_output=as_json)
        assert reply.search_status == status
        assert reply.sources == (('https://example.org/real',) if status == 'urls_present' else ())
        contents, files = render_reply(rt.cfg, reply, json_output=as_json)
        joined = '\n'.join(contents)
        assert (zh if locale == 'zh-TW' else en) in joined
        if status == 'empty':
            assert ('時效資訊待確認' if locale == 'zh-TW' else 'unverified') in joined
        if as_json:
            parts = dict(files)
            assert parts['answer.json'] == model_text.encode()
            assert json.loads(parts['search-sources.json'])['urls'] == list(reply.sources)
            assert b'generated' not in parts['search-sources.json']
            assert 'generated' not in joined
        elif status == 'urls_present':
            assert '<https://example.org/real>' in joined
        assert len(calls) == rt.usage_meter.report()['calls'] == 1
    finally:
        await rt.close()


@pytest.mark.parametrize('web', ['on', 'off'])
@pytest.mark.parametrize('formatting', [True, False])
async def test_youtube_media_search_and_json(config_factory, web, formatting):
    rt, calls = service(config_factory, stream=[answer('{"ok":true}')],
                        text='not an object' if formatting else '{"ok":true}',
                        metadata={'searchContentList': []})
    try:
        reply = await rt.ask(**USER, question='https://youtu.be/example', web=web, json_output=True,
                             files=(InputFile('pic.png', b'\x89PNG\r\n\x1a\nexample'), InputFile('note.txt', b'note')))
        assert json.loads(reply.text) == {'ok': True}
        assert [r for r, _ in calls] == ['assets', 'chat-with-ai'] + ['completions'] * formatting
        assert rt.usage_meter.report()['calls'] == 2 + formatting
        prompt = calls[1][1]['promptObject']
        assert 'https://youtu.be/example' in prompt['prompt'] and 'note' in prompt['prompt']
        assert prompt['attachments']['images'] == ['image-ref']
        assert prompt['settings']['webSearchSettings']['webSearch'] is (web == 'on')
        assert reply.search_status == ('empty' if web == 'on' else None)
    finally:
        await rt.close()


async def test_search_preserves_tool_result_without_model_draft(config_factory):
    stream = [sse([call('calculator', '{"expression":"6*7"}')]),
              sse([delta({'content': 'discard draft'}), call('web_search', id='second')])]
    rt, calls = service(config_factory, stream=stream)
    try:
        await rt.ask(**USER, question='verify result')
        assert [r for r, _ in calls] == ['completions', 'completions', 'chat-with-ai']
        prompt = calls[-1][1]['promptObject']['prompt']
        assert 'calculator' in prompt and '42' in prompt and 'discard draft' not in prompt
        assert rt.usage_meter.report()['calls'] == 3 and rt.quota.counts(303) == (1, 1)
    finally:
        await rt.close()


@pytest.mark.parametrize('reason', ['provider', 'disabled', 'extra'])
async def test_forced_unavailable_search_before_file_read(config, reason):
    cfg = replace(config, search_enabled=reason != 'disabled', extra_enabled=reason != 'extra')
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    try:
        with pytest.raises(RequestError):
            await rt.ask(**USER, web='on', question='test', load_files=lambda: pytest.fail('downloaded'))
        assert not rt.provider.calls and rt.quota.counts(303) == (0, 0)
    finally:
        await rt.close()


@pytest.mark.parametrize('text,finish', [('{"ok":true}', 'length'), ('partial', 'stop')])
async def test_no_repair_of_failed_native_json(config_factory, text, finish):
    rt, calls = service(config_factory, stream=[sse([delta({'content': text}, finish)])], tool_max_rounds=0)
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question='q', json_output=True)
        assert len(calls) == 1 and calls[0][1]['response_format'] == {'type': 'json_object'}
        assert not rt.history.items
    finally:
        await rt.close()
