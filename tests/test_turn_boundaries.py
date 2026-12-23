"""Offline checks at the transport, response and next-turn boundaries."""
import json
import logging
from contextlib import asynccontextmanager
from email import policy
from email.parser import BytesParser
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from botmenagerie import onemin, runtime
from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import render_reply
from botmenagerie.providers import ProviderError
from link_fixtures import USER, answer
from test_parity import call, sse

pytestmark = pytest.mark.asyncio

OLD, BEFORE, OTHER = 'oldPrompt608', 'oldReply417', 'otherScope980'
SEARCH, FOUND = 'searchRequest267', 'searchReply932'
EARLIER_URL = 'https://example.org/previous405'
CURRENT_URL = 'https://example.org/current372'
ASK, NOTE, QUOTE = 'request875', 'document643', 'quote291'
DRAFT, FINAL = 'currentDraft410', 'currentAnswer384'
NEXT, LAST = 'followUp510', 'finalReply336'
IMAGE = b'\x89PNG\r\n\x1a\nimageBytes738'
REF = 'imageRef602'
FILE = 'notes527.txt'
PAGE = 'https://example.org/embedded672'
REFERENCE = json.dumps(dict(author='self', text=QUOTE, truncated=False))
TOOL_ID, ARGUMENT, PREVIEW = 'unsolicited814', '738402615', 'rejectedPreview735'
FORBIDDEN = (OLD, BEFORE, OTHER)
MATERIAL = (ASK, FILE, NOTE, QUOTE, PAGE)
BATCHES = [('calculator', 'web_search'), ('web_search', 'read_public_links'),
           ('read_public_links', 'calculator')]


def absent(value, *markers):
    text = str(value)
    for marker in markers:
        assert marker not in text


def check_followup(payload, *markers):
    messages = [m for m in payload['messages'] if m['role'] != 'system']
    assert [(m['role'], m['content']) for m in messages] == [
        ('user', OLD), ('assistant', BEFORE), ('user', NEXT)]
    assert 'web_search' in {t['function']['name'] for t in payload['tools']}
    absent(payload, OTHER, *markers)


def check_material(body, *, web):
    absent(body, *FORBIDDEN, SEARCH, FOUND, EARLIER_URL)
    assert not body.get('tools')
    if 'promptObject' in body:
        obj = body['promptObject']
        assert obj['settings']['webSearchSettings']['webSearch'] is web
        assert obj['settings']['withMemories'] is False and not obj.get('tools')
        start = obj['prompt'].index('[{"role":')
        absent(obj['prompt'][:start], *MATERIAL)
        user, = json.loads(obj['prompt'][start:])
    else:
        assert not web
        system, user = body['messages']
        assert system['role'] == 'system'
        absent(system, *MATERIAL)
    assert user['role'] == 'user'
    data = json.loads(user['content'])
    assert data['question'] == ASK
    assert all(marker in str(data) for marker in (FILE, NOTE, QUOTE, PAGE))
    return user['content']


def check_upload(request):
    assert request.method == 'POST' and not request.url.query
    content_type = request.headers['content-type']
    header = b'Content-Type: ' + content_type.encode('ascii') + b'\r\n\r\n'
    message = BytesParser(policy=policy.default).parsebytes(header + request.content)
    assert message.get_content_type() == 'multipart/form-data'
    part, = message.iter_parts()
    assert part.get_param('name', header='content-disposition') == 'asset'
    assert part.get_filename() == 'image.png'
    assert part.get_payload(decode=True) == IMAGE
    absent(request.content, *FORBIDDEN, *MATERIAL)


def forged_batch(names):
    args = {'calculator': {'expression': ARGUMENT}, 'web_search': {}, 'read_public_links': {'indices': [1]}}
    calls = [dict(index=i, id=TOOL_ID + str(i), type='function',
                  function=dict(name=name, arguments=json.dumps(args[name])))
             for i, name in enumerate(names)]
    delta = dict(content=PREVIEW, tool_calls=calls)
    event = dict(choices=[dict(index=0, delta=delta, finish_reason='tool_calls')])
    return httpx.Response(200, content=('data: ' + json.dumps(event) + '\n\ndata: [DONE]\n\n').encode())


def check_private_logs(ledger, caplog):
    report = ledger.report(1, True)
    absent((caplog.text, report, report['csv'].decode('utf-8-sig')), *FORBIDDEN, *MATERIAL,
           SEARCH, FOUND, EARLIER_URL, CURRENT_URL, DRAFT, FINAL, TOOL_ID, ARGUMENT, PREVIEW,
           'imageBytes738', REF, NEXT, LAST)


def check_search_flow(calls, mode):
    web = mode == 'on'
    assert [route for route, _ in calls] == [
        'completions', 'completions', 'chat-with-ai',
        *(['chat-with-ai'] if web else []), 'completions', 'completions']
    bodies = [body for _, body in calls]
    assert BEFORE in str(bodies[1]) and SEARCH in str(bodies[1])
    assert 'web_search' in {t['function']['name'] for t in bodies[1]['tools']}
    lookup = bodies[2]['promptObject']
    assert lookup['settings']['webSearchSettings']['webSearch'] is True
    assert lookup['settings']['withMemories'] is False
    assert SEARCH in lookup['prompt'] and not bodies[2].get('tools')
    absent(bodies[2], *FORBIDDEN)
    raw = check_material(bodies[3], web=web)
    if web:
        repair = bodies[4]
        assert not repair.get('tools')
        system, user = repair['messages']
        assert system['role'] == 'system' and user['role'] == 'user'
        absent(system, *MATERIAL, CURRENT_URL, DRAFT)
        absent(repair, *FORBIDDEN, SEARCH, FOUND, EARLIER_URL)
        data = json.loads(user['content'])
        assert data['question'] == raw and data['result'] == DRAFT and CURRENT_URL in str(data)
    check_followup(bodies[-1], SEARCH, FOUND, EARLIER_URL, CURRENT_URL, *MATERIAL, DRAFT, FINAL)


def check_image_flow(calls, upload):
    assert [route for route, _ in calls] == ['assets', 'chat-with-ai', 'completions']
    check_upload(upload)
    body = calls[1][1]
    assert 'promptObject' in body
    check_material(body, web=False)
    assert body['promptObject']['attachments'] == {'images': [REF], 'files': []}
    absent(body, 'imageBytes738')
    check_followup(calls[-1][1], *MATERIAL, FINAL, REF, 'imageBytes738')


KEY = (101, 202, 303, False)
DOCUMENT = InputFile(FILE, (NOTE + ' ' + PAGE).encode())


def unified(text, source=None):
    detail = {'resultObject': [text]}
    if source:
        detail['promptObject'] = {'searchContentList': [source]}
    return httpx.Response(200, json={'aiRecord': {'status': 'SUCCESS', 'aiRecordDetail': detail}})


@asynccontextmanager
async def session(config_factory, caplog, responses, *, questions):
    caplog.set_level(logging.DEBUG)
    cfg = config_factory('onemin', history_enabled=True, onemin_interactive_enabled=True,
                         auto_search_tool_enabled=True, local_tools_enabled=True, url_read_enabled=True,
                         tool_max_rounds=2,
                         cooldown_seconds=0, user_daily_limit=questions, group_daily_limit=questions)
    calls = []

    def handle(request):
        route = request.url.path.rsplit('/', 1)[-1]
        calls.append((route, request if route == 'assets' else json.loads(request.content)))
        assert len(calls) <= len(responses), 'Unexpected outbound request'
        return responses[len(calls) - 1]

    def client():
        return httpx.AsyncClient(base_url='https://example.invalid/', transport=httpx.MockTransport(handle))

    provider = onemin.OneminAdapter(cfg, client=client(), extra_client=client())
    rt = runtime.Runtime(cfg, provider, quota=runtime.Quota(':memory:'))
    try:
        rt.history.add((101, 202, 303, True), OTHER, OTHER)
        if questions == 2:
            rt.history.add(KEY, OLD, BEFORE)
        yield rt, calls
    finally:
        await rt.close()


def counts(rt, calls, questions, attempts):
    assert rt.quota.counts(USER['user_id']) == (questions, questions)
    report = rt.usage_meter.report()
    assert report['questions'] == questions
    assert report['calls'] == len(calls) == attempts


@pytest.mark.parametrize('mode', ['auto', 'off', 'on'])
async def test_search_then_json_with_distinct_sources(config_factory, caplog, mode):
    responses = [answer(BEFORE), sse([call('web_search')]), unified(FOUND, EARLIER_URL)]
    if mode == 'on':
        responses.append(unified(DRAFT, CURRENT_URL))
    responses.extend([answer(json.dumps({'result': FINAL})), answer(LAST)])
    async with session(config_factory, caplog, responses, questions=4) as (rt, calls):
        assert (await rt.ask(**USER, question=OLD)).text == BEFORE
        before = rt.history.get(KEY)
        counts(rt, calls, 1, 1)
        search = await rt.ask(**USER, question=SEARCH)
        assert search.text == FOUND and search.sources == (EARLIER_URL,)
        assert rt.history.get(KEY) == before
        counts(rt, calls, 2, 3)

        reply = await rt.ask(**USER, question=ASK, web=mode, json_output=True,
                             files=(DOCUMENT,), quoted_context=REFERENCE)
        assert json.loads(reply.text) == {'result': FINAL}
        contents, files = render_reply(rt.cfg, reply, json_output=True)
        docs = {name: json.loads(raw) for name, raw in files}
        if mode == 'on':
            assert docs.pop('search-sources.json')['urls'] == [CURRENT_URL]
        assert docs == {'answer.json': {'result': FINAL}}
        absent(contents, EARLIER_URL, FOUND, DRAFT, FINAL)
        assert rt.history.get(KEY) == before
        counts(rt, calls, 3, 4 + int(mode == 'on'))
        assert (await rt.ask(**USER, question=NEXT)).text == LAST
        counts(rt, calls, 4, 5 + int(mode == 'on'))
        check_search_flow(calls, mode)
        check_private_logs(rt.usage_meter, caplog)


async def test_multipart_contains_only_the_current_image(config_factory, caplog):
    responses = [httpx.Response(200, json={'key': REF}), unified(FINAL), answer(LAST)]
    async with session(config_factory, caplog, responses, questions=2) as (rt, calls):
        before = rt.history.get(KEY)
        reply = await rt.ask(**USER, question=ASK, web='off', quoted_context=REFERENCE,
                             files=(DOCUMENT, InputFile('image.png', IMAGE)))
        assert reply.text == FINAL and rt.history.get(KEY) == before
        counts(rt, calls, 1, 2)
        assert (await rt.ask(**USER, question=NEXT)).text == LAST
        counts(rt, calls, 2, 3)
        check_image_flow(calls, calls[0][1])
        check_private_logs(rt.usage_meter, caplog)


@pytest.mark.parametrize('names', BATCHES)
async def test_unsolicited_tool_batch_preserves_prior_history(config_factory, caplog, monkeypatch, names):
    execute = Mock(side_effect=AssertionError('Unexpected local action'))
    read = AsyncMock(side_effect=AssertionError('Unexpected page read'))
    monkeypatch.setattr(onemin, 'run_tool', execute)
    monkeypatch.setattr(runtime, 'read_public_links', read)
    responses = [forged_batch(names), answer(LAST)]
    async with session(config_factory, caplog, responses, questions=2) as (rt, calls):
        before = rt.history.get(KEY)
        preview = AsyncMock()
        with pytest.raises(ProviderError) as error:
            await rt.ask(**USER, question=ASK, web='auto', files=(DOCUMENT,),
                         quoted_context=REFERENCE, progress=preview)
        counts(rt, calls, 1, 1)
        execute.assert_not_called()
        read.assert_not_called()
        preview.assert_not_called()
        absent(error.value, *MATERIAL, PREVIEW, TOOL_ID, ARGUMENT)
        assert rt.history.get(KEY) == before
        assert calls[0][0] == 'completions'
        check_material(calls[0][1], web=False)
        assert (await rt.ask(**USER, question=NEXT)).text == LAST
        counts(rt, calls, 2, 2)
        assert calls[-1][0] == 'completions'
        check_followup(calls[-1][1], *MATERIAL, PREVIEW, TOOL_ID, ARGUMENT)
        check_private_logs(rt.usage_meter, caplog)
