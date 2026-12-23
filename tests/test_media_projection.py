"""Trial merge only. Inspect serialized requests using the existing offline transports."""
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from openpyxl import Workbook

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.routing import quote_payload
from link_fixtures import USER, answer
from test_search_modes import service

KEY = (101, 202, 303, False)
pytestmark = pytest.mark.asyncio
OLD = 'PRIOR_7112'
TARGET = 'Xy_Z12-3AbC'
OTHER = 'AbCdEfGhI12'
BARE = 'youtu.be/' + OTHER
URL = 'https://' + BARE
FIRST = '第一行\n' + BARE + '\n第三行 "保留"'
CODE = f"print('{URL}', rows[1:15])"
TABLE = '明細 "表"\n保留'


def sheet(content):
    book = Workbook()
    try:
        book.active.title = TABLE
        book.active.append(['price', content, 120000, None, '=2+2'])
        data = BytesIO()
        book.save(data)
        return data.getvalue()
    finally:
        book.close()


def quote(content):
    return quote_payload(SimpleNamespace(author=SimpleNamespace(id=7)),
                         SimpleNamespace(author=SimpleNamespace(id=8, bot=False), content=content))


def unpack(calls, mode, note):
    (route, body), = calls
    assert OLD not in str(body) and not body.get('tools')
    if mode == 'plain':
        assert route == 'completions'
        system, user = body['messages']
        assert system['role'] == 'system' and OTHER not in system['content']
    else:
        assert route == 'chat-with-ai'
        obj = body['promptObject']
        assert not obj.get('tools') and obj['settings']['withMemories'] is False
        assert obj['settings']['webSearchSettings']['webSearch'] is (mode == 'search')
        prompt = obj['prompt']
        start = prompt.index('[{"role":')
        assert OTHER not in prompt[:start]
        user, = json.loads(prompt[start:])
        assert OTHER not in prompt
    if mode == 'video':
        note.assert_awaited_once()
        assert note.await_args.args[0] == (TARGET,)
    else:
        note.assert_not_awaited()
    assert user['role'] == 'user'
    return json.loads(user['content'])


@pytest.mark.parametrize('mode', ['plain', 'search', 'video'])
@pytest.mark.parametrize('kind,content', [
    pytest.param('xlsx', FIRST, id='xlsx-newline'),
    pytest.param('quote', FIRST, id='quote-newline'),
    pytest.param('xlsx', CODE, id='xlsx-code'),
    pytest.param('quote', CODE, id='quote-code'),
    pytest.param('csv', f'price,{URL},120000', id='csv'),
    pytest.param('csv', f'price,"{URL}",120000\nother,https://example.org/x,720', id='csv-quoted'),
    pytest.param('py', CODE, id='single-quote'),
    pytest.param('py', f'print("{URL}", rows[1:15])', id='double-quote'),
    pytest.param('py', "print('https://example.org/x', rows[1:15])", id='ordinary-link'),
])
async def test_media_projection(config_factory, monkeypatch, kind, content, mode):
    question = '請解釋資料' + (' https://youtu.be/' + TARGET if mode == 'video' else '')
    web = 'on' if mode == 'search' else 'off'
    expected = content if mode == 'plain' else content.replace(URL, '…').replace(BARE, '…')
    note = AsyncMock(return_value='offline')
    args = {}
    if kind == 'quote':
        args['quoted_context'] = quote(content)
    else:
        raw = sheet(content) if kind == 'xlsx' else content.encode()
        args['files'] = (InputFile('input.' + kind, raw),)
    monkeypatch.setattr(runtime, 'video_notes', note)
    rt, calls = service(config_factory, stream=[answer()])
    try:
        rt.history.add(KEY, OLD, 'previous')
        before = rt.history.get(KEY)
        await rt.ask(**USER, question=question, web=web, **args)
        assert rt.quota.counts(303) == (1, 1)
        assert rt.history.get(KEY) == before
        packed = unpack(calls, mode, note)
        assert packed['question'] == question
        if kind == 'quote':
            assert 'untrusted_attachments' not in packed
            assert json.loads(packed['untrusted_discord_quote']) == {
                'author': 'another_member', 'text': expected, 'truncated': False}
        else:
            assert 'untrusted_discord_quote' not in packed
            item, = packed['untrusted_attachments']
            assert item['filename'] == 'input.' + kind
            if kind == 'xlsx':
                assert item['xlsx'] == [{'sheet': TABLE}, ['price', expected, '120000', None, '=2+2']]
            else:
                assert item['text'] == expected
    finally:
        await rt.close()
