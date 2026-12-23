"""Capability parity tests run without external credentials or paid requests."""
from dataclasses import replace
from io import BytesIO
import json
import zipfile

import httpx
import pytest

from botmenagerie.assets import (InputFile, prepare_files, AttachmentError,
                                  MAX_LOCAL_CHARS)
from botmenagerie.discord_bot import search_attachment, read_files
from botmenagerie.onemin import OneminAdapter
from botmenagerie.providers import Reply, ProviderError
from botmenagerie.runtime import Runtime, Quota, RequestError
from botmenagerie.web_evidence import web_requested, search_evidence


def test_text_files_and_untrusted_instruction_boundary():
    r = prepare_files([InputFile('example.py', b'print(42)')])
    assert not r.remote
    assert 'untrusted' in r.local_text and 'print(42)' in r.local_text


def test_bad_extension_and_path_rejected():
    for name in ('evil.exe', '../secret.txt', 'dir/file.txt', 'a\\b.txt', '.env'):
        with pytest.raises(AttachmentError):
            prepare_files([InputFile(name, b'data')])


def test_binary_spoofing_is_rejected():
    for name in ('image.png', 'image.webp', 'image.gif', 'image.jpeg', 'fake.pdf', 'fake.docx'):
        with pytest.raises(AttachmentError):
            prepare_files([InputFile(name, b'nothing')])


def test_text_decode_non_utf8_cp950():
    r = prepare_files([InputFile('a.txt', '繁體中文'.encode('cp950'))])
    assert '繁體中文' in r.local_text


def test_bounded_attachments():
    with pytest.raises(AttachmentError):
        prepare_files([InputFile('a.txt', b'a')] * 3)
    with pytest.raises(AttachmentError):
        prepare_files([InputFile('a.txt', b'x' * (8 * 1024 * 1024 + 1))])
    with pytest.raises(AttachmentError):
        prepare_files([InputFile('a.txt', b'x' * (MAX_LOCAL_CHARS + 1))])
    files = [InputFile('a.txt', b'x' * MAX_LOCAL_CHARS), InputFile('b.txt', b'y' * MAX_LOCAL_CHARS)]
    text = prepare_files(files).local_text
    assert 'x' * MAX_LOCAL_CHARS in text and 'y' * MAX_LOCAL_CHARS in text
    with pytest.raises(AttachmentError):
        prepare_files(files, max_text_chars=MAX_LOCAL_CHARS - 1)
    with pytest.raises(AttachmentError):
        prepare_files([files[0], InputFile('b.txt', b'y' * (MAX_LOCAL_CHARS + 1))])


def test_valid_remote_formats_and_docx_limit():
    png = b'\x89PNG\r\n\x1a\n' + b'PNG DATA'
    pdf = b'%PDF-1.4\nrest'
    z = BytesIO()
    with zipfile.ZipFile(z, 'w') as f:
        f.writestr('[Content_Types].xml', '<Types/>')
        f.writestr('word/document.xml', '<w:document/>')
    r = prepare_files([InputFile('a.png', png), InputFile('manual.docx', z.getvalue())])
    assert [f.name for f in r.remote] == ['a.png', 'manual.docx']
    assert prepare_files([InputFile('d.pdf', pdf)]).remote[0].name == 'd.pdf'
    z = BytesIO()
    with zipfile.ZipFile(z, 'w', compression=zipfile.ZIP_DEFLATED) as f:
        f.writestr('[Content_Types].xml', '<Types/>')
        f.writestr('word/document.xml', 'x' * (21 * 1024 * 1024))
    with pytest.raises(AttachmentError):
        prepare_files([InputFile('huge.docx', z.getvalue())])


def test_xlsx_truncation_reports_cropped_cells():
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(['example', 'x' * 4000])
    sheet = wb.create_sheet('Second')
    sheet.append(['last'])
    data = BytesIO(); wb.save(data); wb.close()
    r = prepare_files([InputFile('sheet.xlsx', data.getvalue())])
    assert r.truncated and '[部分資料已省略' in r.local_text
    assert {'sheet': 'Second'} in json.loads(r.local_text)['untrusted_attachments'][0]['xlsx']
    assert 'last' in r.local_text
    assert 'x' * 3001 not in r.local_text


def test_search_policy_and_evidence():
    assert web_requested('on', 'anything')
    assert not web_requested('auto', '最新新聞')
    assert not web_requested('auto', 'explain Python basics')
    assert not web_requested('off', '最新新聞')
    with pytest.raises(ValueError):
        web_requested('unsupported', 'any')
    detail = {'promptObject': {'searchContentList': [
        {'url': 'https://example.com/1'},
        {'link': 'https://example.com/1'},
        'https://example.net/ok',
        {'url': 'https://user:pw@private.invalid'},
        {'url': 'file:///etc/passwd'},
        {'url': 'https://['},
    ]}}
    urls, status, count = search_evidence(detail)
    assert urls == ('https://example.com/1', 'https://example.net/ok')
    assert status == 'urls_present' and count == 6
    assert search_evidence({}) == ((), 'missing', 0)
    assert search_evidence({'promptObject': []}) == ((), 'unexpected_type', 0)
    assert search_evidence({'promptObject': {'searchContentList': [
        'https://@example.org', 'https://example.org:not-a-port', 'https://example.org/\x01',
    ]}}) == ((), 'entries_without_urls', 3)
    assert search_evidence({'promptObject': {'searchContentList': []}}) == ((), 'empty', 0)
    assert search_evidence({'promptObject': {'searchContentList': 'bad'}}) == ((), 'unexpected_type', 0)


def test_source_sidecar_has_only_provider_metadata():
    r = Reply('{"answer":3}', sources=('https://example.org',), search_status='urls_present', search_entries=1)
    name, b = search_attachment(r)
    assert name == 'search-sources.json'
    assert json.loads(b) == {'requested': True, 'status': 'urls_present', 'entries': 1,
                             'urls': ['https://example.org']}
    assert search_attachment(Reply('{"answer":3}')) is None


def mock_client(handler, base_url):
    return httpx.AsyncClient(base_url=base_url, transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_onemin_media_search_json_and_sources(config_factory):
    calls = []
    def api(r):
        calls.append(r.url.path)
        assert r.headers['API-KEY'] == 'fake-test-token'
        if r.url.path.endswith('/assets'):
            assert b'filename="test.png"' in r.content
            return httpx.Response(200, json={'key': 'images/test.png'})
        payload = json.loads(r.content)
        assert payload['type'] == 'UNIFY_CHAT_WITH_AI'
        assert payload['promptObject']['settings']['withMemories'] is False
        assert payload['promptObject']['settings']['webSearchSettings']['webSearch'] is True
        assert payload['promptObject']['attachments'] == {'images': ['images/test.png'], 'files': []}
        assert 'status' not in payload['promptObject']['attachments']
        return httpx.Response(200, json={'aiRecord': {'status': 'SUCCESS', 'aiRecordDetail': {
            'resultObject': ['{"objects":["tree"],"colors":["green"]}'],
            'promptObject': {'searchContentList': [{'url': 'https://example.org/photo'}]}}}})
    def forbidden(r):
        raise AssertionError('No formatting should be needed for already-valid JSON')
    cfg = config_factory('onemin')
    p = OneminAdapter(cfg, client=mock_client(forbidden, cfg.base_url),
                      extra_client=mock_client(api, 'https://api.1min.ai/api/'))
    try:
        reply = await p.complete_advanced('persona', [], 'Describe image', web=True,
                                          files=(InputFile('test.png', b'\x89PNG\r\n\x1a\nrest'),),
                                          json_output=True)
        assert json.loads(reply.text) == {'objects': ['tree'], 'colors': ['green']}
        assert reply.sources == ('https://example.org/photo',)
        assert reply.search_status == 'urls_present'
        assert calls == ['/api/assets', '/api/chat-with-ai']
    finally:
        await p.close()


def sse(text, *, finish='stop', complete=True):
    items = [{'choices': [{'delta': {'content': text}, 'finish_reason': finish}]}]
    payload = ''.join('data: ' + json.dumps(x) + '\n\n' for x in items)
    if complete:
        payload += 'data: [DONE]\n\n'
    return httpx.Response(200, content=payload.encode('utf-8'))


@pytest.mark.asyncio
async def test_onemin_invalid_unified_json_formats_once(config_factory):
    events = []
    def unified(r):
        events.append('unified')
        return httpx.Response(200, json={'aiRecord': {'status': 'SUCCESS', 'aiRecordDetail': {
            'resultObject': ['Search found data; not JSON.'],
            'promptObject': {'searchContentList': [{'url': 'https://example.org/fact'}]}}}})
    def format_once(r):
        events.append('format')
        p = json.loads(r.content)
        assert p['response_format'] == {'type': 'json_object'}
        assert p['stream'] is True
        assert 'searchContentList' not in p['messages'][-1]['content']
        return sse('{"fact":"yes"}')
    cfg = config_factory('onemin')
    p = OneminAdapter(cfg, client=mock_client(format_once, cfg.base_url),
                      extra_client=mock_client(unified, 'https://api.1min.ai/api/'))
    try:
        result = await p.complete_advanced('persona', [], 'Find something', web=True, json_output=True)
        assert json.loads(result.text) == {'fact': 'yes'}
        assert result.sources == ('https://example.org/fact',)
        assert events == ['unified', 'format']
    finally:
        await p.close()


@pytest.mark.asyncio
async def test_json_formatter_truncation_does_not_retry(config_factory):
    calls = []
    def unified(r):
        calls.append('unified')
        return httpx.Response(200, json={'aiRecord': {'status': 'SUCCESS', 'aiRecordDetail': {
            'resultObject': ['plain text']}}})
    def fmt(r):
        calls.append('format')
        return sse('{"partial":', finish='length')
    cfg = config_factory('onemin')
    p = OneminAdapter(cfg, client=mock_client(fmt, cfg.base_url),
                      extra_client=mock_client(unified, 'https://api.1min.ai/api/'))
    try:
        with pytest.raises(ProviderError):
            await p.complete_advanced('persona', [], 'q', web=True, json_output=True)
        assert calls == ['unified', 'format']
    finally:
        await p.close()


@pytest.mark.asyncio
async def test_unified_failure_not_retried(config_factory):
    calls = []
    def bad(r):
        calls.append('failed')
        return httpx.Response(502, json={'error': 'secret-data'})
    cfg = config_factory('onemin')
    p = OneminAdapter(cfg, extra_client=mock_client(bad, 'https://api.1min.ai/api/'))
    try:
        with pytest.raises(ProviderError) as exc:
            await p.complete_advanced('persona', [], 'q', web=True)
        assert calls == ['failed'] and 'secret-data' not in str(exc.value)
    finally:
        await p.close()


@pytest.mark.asyncio
async def test_unsupported_features_dont_count(config, config_factory):
    from botmenagerie.providers import create_provider
    p = create_provider(config)
    runtime = Runtime(config, p, quota=Quota(':memory:'))
    args = dict(guild_id=101, channel_id=202, user_id=303, private=True, question='q')
    try:
        with pytest.raises(RequestError, match='support web'):
            await runtime.ask(**args, web='on')
        with pytest.raises(RequestError, match='media'):
            await runtime.ask(**args, files=(InputFile('photo.png', b'\x89PNG\r\n\x1a\n'),))
        with pytest.raises(RequestError, match='YouTube'):
            await runtime.ask(**(args | {'question': 'https://youtu.be/abcdef'}))
        assert runtime.quota.counts(303) == (0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_feature_switches_dont_count(config):
    from botmenagerie.providers import create_provider
    cfg = replace(config, extra_enabled=False, search_enabled=True,
                  attachments_enabled=True, youtube_enabled=True)
    runtime = Runtime(cfg, create_provider(cfg), quota=Quota(':memory:'))
    args = dict(guild_id=101, channel_id=202, user_id=303, private=True, question='q')
    try:
        with pytest.raises(RequestError, match='disabled'):
            await runtime.ask(**args, web='on')
        with pytest.raises(RequestError, match='disabled'):
            await runtime.ask(**args, files=(InputFile('note.txt', b'hello'),))
        with pytest.raises(RequestError, match='disabled'):
            await runtime.ask(**(args | {'question': 'https://youtu.be/abcdef'}))
        assert runtime.quota.counts(303) == (0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_bad_attachment_not_counted(config):
    from botmenagerie.providers import create_provider
    runtime = Runtime(config, create_provider(config), quota=Quota(':memory:'))
    try:
        with pytest.raises(RequestError, match='match filename'):
            await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=True,
                              question='q', files=(InputFile('photo.png', b'forged'),))
        assert runtime.quota.counts(303) == (0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_memory_switch_off(config):
    from botmenagerie.providers import create_provider
    attempts = []
    def mock(r):
        p = json.loads(r.content)
        attempts.append(p['messages'])
        return httpx.Response(200, json={'choices': [{'message': {'content': 'hello'}, 'finish_reason': 'stop'}]})
    cfg = replace(config, history_enabled=False, cooldown_seconds=0)
    p = create_provider(cfg, client=mock_client(mock, cfg.base_url))
    runtime = Runtime(cfg, p, quota=Quota(':memory:'))
    kw = dict(guild_id=101, channel_id=202, user_id=303, private=False)
    try:
        await runtime.ask(**kw, question='first')
        await runtime.ask(**kw, question='second')
        assert len(attempts) == 2
        assert len(attempts[1]) == 2
        assert attempts[1][0]['role'] == 'system' and attempts[1][0]['content'].startswith(cfg.system_prompt)
        assert 'history disabled or unsupported' in attempts[1][0]['content']
        assert attempts[1][1] == {'role': 'user', 'content': 'second'}
        assert runtime.history.items == {}
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_local_files_work_with_other_text_providers(config):
    from botmenagerie.providers import create_provider
    requests = []
    def mock(r):
        requests.append(json.loads(r.content))
        return httpx.Response(200, json={'choices': [{'message': {'content': 'ok'}, 'finish_reason': 'stop'}]})
    cfg = replace(config, cooldown_seconds=0)
    r = Runtime(cfg, create_provider(cfg, client=mock_client(mock, cfg.base_url)), quota=Quota(':memory:'))
    try:
        await r.ask(guild_id=101, channel_id=202, user_id=303, private=False,
                    question='Summarize', files=(InputFile('notes.txt', b'hello'),))
        assert 'notes.txt' in requests[0]['messages'][-1]['content']
        assert 'untrusted' in requests[0]['messages'][-1]['content']
    finally:
        await r.close()


@pytest.mark.asyncio
async def test_discord_read_files_rejects_oversize():
    class Fake:
        filename='a.png'
        size=MAX_LOCAL_CHARS * 1000
        async def read(self):
            raise AssertionError('Must not download oversized file')
    with pytest.raises(RequestError, match='exceeds 8 MiB'):
        await read_files([Fake()])


def test_configurable_feature_flags(config, tmp_path):
    from botmenagerie.config import Config
    (tmp_path / 'persona.txt').write_text('System', encoding='utf-8')
    values = {
        'PROVIDER': 'onemin', 'MODEL': 'test-model', 'API_KEY': 'fake-test-token',
        'PROMPT_FILE': 'persona.txt', 'DISCORD_TOKEN': 'fake-discord-token',
        'DISCORD_GUILD_ID': '1001', 'DISCORD_CHANNEL_ID': '1002', 'OWNER_USER_ID': '1003',
        'EXTRA_ENABLED': 'false', 'SEARCH_ENABLED': 'false',
        'ATTACHMENTS_ENABLED': 'true', 'YOUTUBE_ENABLED': 'false',
        'JSON_ENABLED': 'false', 'HISTORY_ENABLED': 'false',
    }
    cfg = Config.from_env(values, root=tmp_path)
    assert cfg.provider == 'onemin'
    assert not cfg.extra_enabled and not cfg.search_enabled and cfg.attachments_enabled
    assert not cfg.youtube_enabled and not cfg.json_enabled and not cfg.history_enabled


@pytest.mark.asyncio
async def test_json_disabled_before_quota(config):
    from botmenagerie.providers import create_provider
    cfg = replace(config, json_enabled=False)
    runtime = Runtime(cfg, create_provider(cfg), quota=Quota(':memory:'))
    try:
        with pytest.raises(RequestError, match='JSON output is disabled'):
            await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=False,
                              question='test', json_output=True)
        assert runtime.quota.counts(303) == (0, 0)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_fresh_question_without_search_discloses_limitation(config):
    from botmenagerie.providers import create_provider
    seen = []
    def mock(r):
        seen.append(json.loads(r.content))
        return httpx.Response(200, json={'choices': [{'message': {'content': 'unknown'}, 'finish_reason': 'stop'}]})
    cfg = replace(config, search_enabled=False)
    p = create_provider(cfg, client=mock_client(mock, cfg.base_url))
    runtime = Runtime(cfg, p, quota=Quota(':memory:'))
    try:
        await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=True,
                          question='latest version?', web='auto')
        assert len(seen) == 1
        assert 'No live search is available' in seen[0]['messages'][0]['content']
    finally:
        await runtime.close()
