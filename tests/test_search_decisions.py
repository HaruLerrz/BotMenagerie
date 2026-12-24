"""Check real request builders and accounting with synthetic, offline provider replies."""
import json
from dataclasses import replace
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie import runtime
from botmenagerie.assets import InputFile
from botmenagerie.discord_bot import build_client, render_reply
from botmenagerie.providers import ProviderError, create_provider
from botmenagerie.public_links import LinkResult
from botmenagerie.request_safety import AccessRevoked
from botmenagerie.runtime import AccessError, Quota, RequestError, Runtime
from link_fixtures import USER, answer, direct_answer, selection
from test_access_reply import reference
from test_parity import Message, fake_discord
from test_search_modes import service
from test_slash_visibility import interaction, submit


pytestmark = pytest.mark.asyncio
QUESTION = '不要搜尋，只翻譯「天氣」與 print("latest")'
SOURCE = 'https://example.org/service-source'


def tool(index=0, ident='s1', name='web_search', args='{}'):
    return dict(index=index, id=ident, type='function', function=dict(name=name, arguments=args))


def request(*calls):
    choice = dict(index=0, delta=dict(tool_calls=list(calls)), finish_reason='tool_calls')
    event = json.dumps(dict(choices=[choice]))
    return httpx.Response(200, content=f'data: {event}\n\ndata: [DONE]\n\n'.encode())


def names(payload):
    return {entry['function']['name'] for entry in payload.get('tools', ())}


@pytest.mark.parametrize('batch', [
    (tool(args=''),), (tool(args='[]'),), (tool(args='null'),), (tool(args='{}' + '\xa0'),),
    (tool(args='{"query":"news"}'),), (tool(args={}),), (tool(ident=' '),), (tool(index=True),),
    (tool(), tool(1, 's2')), (tool(), tool(1, 's1', 'calculator', '{"expression":"1"}')),
    (tool(), tool(1, 's2', 'calculator', '{"expression":false}')),
    (tool(name='calculator', args='{"expression":"1","expression":"2"}'), tool(1, 's2')),
    (tool(name='other'), tool(1, 's2')), (tool(), tool(1, 's2', 'other')),
])
async def test_invalid_batch_never_dispatches_or_retries(config_factory, batch):
    rt, calls = service(config_factory, stream=[request(*batch)], local_tools_enabled=True)
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question=QUESTION, web='auto')
        counted(rt, calls, 1)
        assert calls[0][0] == 'completions' and 'web_search' in names(calls[0][1])
        assert not rt.history.items
    finally:
        await rt.close()


def counted(rt, calls, total):
    report = rt.usage_meter.report()
    assert rt.quota.counts(303) == (1, 1) and not rt._active
    assert report['questions'] == 1 and report['calls'] == len(calls) == total


@pytest.mark.parametrize('mode', ['auto', 'off', 'on'])
@pytest.mark.parametrize('switches', [
    {}, dict(extra_enabled=False), dict(search_enabled=False),
    dict(onemin_interactive_enabled=False), dict(auto_search_tool_enabled=False),
    dict(tool_max_rounds=0), dict(local_tools_enabled=False),
    dict(extra_enabled=False, auto_search_tool_enabled=False, local_tools_enabled=False),
])
async def test_switches_and_plain_text(config_factory, switches, mode):
    interactive = switches.get('onemin_interactive_enabled', True)
    response = answer('text only: web_search({})') if interactive else direct_answer()
    rt, calls = service(config_factory, stream=[response], **({'local_tools_enabled': True} | switches))
    try:
        permitted = rt.cfg.extra_enabled and rt.cfg.search_enabled
        if mode == 'on' and not permitted:
            loader = AsyncMock()
            with pytest.raises(RequestError):
                await rt.ask(**USER, question=QUESTION, web=mode, load_files=loader)
            loader.assert_not_awaited()
            assert not calls and not rt._last and not rt.history.items
            assert rt.quota.counts(303) == (0, 0) and rt.usage_meter.report()['questions'] == 0
            return
        reply = await rt.ask(**USER, question=QUESTION, web=mode)
        counted(rt, calls, 1)
        route, payload = calls[0]
        if mode == 'on':
            assert route == 'chat-with-ai'
            assert payload['promptObject']['settings']['webSearchSettings']['webSearch'] is True
        else:
            tools = interactive and rt.cfg.tool_max_rounds > 0
            offered = tools and permitted and mode == 'auto' and rt.cfg.auto_search_tool_enabled
            assert route == 'completions'
            assert ('web_search' in names(payload)) is offered
            assert ('calculator' in names(payload)) is (tools and rt.cfg.local_tools_enabled)
            assert ('No live search' in payload['messages'][0]['content']) is (not offered)
            assert reply.text == ('text only: web_search({})' if interactive else 'Mock answer')
            assert not reply.sources and reply.search_status is None
    finally:
        await rt.close()


@pytest.mark.parametrize('provider', ['openai', 'anthropic'])
async def test_plain_provider_ignores_wording_and_rejects_forced_search(config_factory, provider):
    cfg = config_factory(provider, cooldown_seconds=0, history_enabled=False)
    sent = []

    def respond(req):
        sent.append(json.loads(req.content))
        if provider == 'anthropic':
            return httpx.Response(200, json=dict(content=[dict(type='text', text='Mock answer')]))
        return direct_answer()

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    rt = Runtime(cfg, create_provider(cfg, client=client), quota=Quota(':memory:'))
    try:
        loader = AsyncMock()
        with pytest.raises(RequestError):
            await rt.ask(**USER, question=QUESTION, web='on', load_files=loader)
        loader.assert_not_awaited()
        assert rt.quota.counts(303) == (0, 0) and not rt._last and not sent
        for question in ['說明陣列', QUESTION, 'weathering', 'https://example.org/latest']:
            assert (await rt.ask(**USER, question=question)).text == 'Mock answer'
        assert len(sent) == 4 and all(not names(payload) for payload in sent)
        assert len({p.get('system') or p['messages'][0]['content'] for p in sent}) == 1
        assert rt.usage_meter.report()['calls'] == rt.usage_meter.report()['questions'] == 4
    finally:
        await rt.close()


@pytest.mark.parametrize('revoke', ['permissions', 'search_enabled', 'auto_search_tool_enabled',
                                     'extra_enabled', 'onemin_interactive_enabled', 'tool_max_rounds'])
async def test_recheck_between_tool_and_search_dispatch(config_factory, monkeypatch, revoke):
    rt, calls = service(config_factory, stream=[request(tool())])
    acquire = rt.provider._acquire
    permitted = True

    async def revoke_before_send():
        nonlocal permitted
        await acquire()
        if calls:
            if revoke == 'permissions':
                permitted = False
            else:
                settings = {revoke: 0 if revoke == 'tool_max_rounds' else False}
                rt.provider.cfg = replace(rt.provider.cfg, **settings)

    monkeypatch.setattr(rt.provider, '_acquire', revoke_before_send)
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER, question=QUESTION, access_check=lambda: permitted)
        counted(rt, calls, 1)
        assert calls[0][0] == 'completions' and not rt.history.items
    finally:
        await rt.close()


@pytest.mark.parametrize('mode,owner,field,after', [
    ('auto', 'runtime', 'onemin_interactive_enabled', 0),
    ('auto', 'runtime', 'onemin_interactive_enabled', 1),
    ('auto', 'adapter', 'onemin_interactive_enabled', 0),
    ('on', 'adapter', 'search_enabled', 0),
    ('on', 'adapter', 'extra_enabled', 0),
    ('on', 'adapter', 'search_enabled', 1),
    ('on', 'runtime', 'search_enabled', 0),
    ('on', 'runtime', 'extra_enabled', 1),
])
async def test_runtime_and_adapter_recheck_after_acquire(config_factory, monkeypatch, mode, owner, field, after):
    rt, calls = service(config_factory, stream=[request(tool())])
    target = rt if owner == 'runtime' else rt.provider
    acquire = rt.provider._acquire
    files = (InputFile('pic.png', b'\x89PNG\r\n\x1a\nsample'),) if mode == 'on' and after else ()

    async def change_config_while_waiting():
        await acquire()
        if len(calls) == after:
            target.cfg = replace(target.cfg, **{field: False})

    monkeypatch.setattr(rt.provider, '_acquire', change_config_while_waiting)
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER, question=QUESTION, web=mode, files=files)
        assert [name for name, _ in calls] == (['completions' if mode == 'auto' else 'assets'] if after else [])
        counted(rt, calls, after)
        assert not rt.history.items
    finally:
        await rt.close()


@pytest.mark.parametrize('web', [True, False])
async def test_adapter_checks_search_only_for_requested_unified_search(config_factory, monkeypatch, web):
    rt, calls = service(config_factory, onemin_interactive_enabled=False, auto_search_tool_enabled=False)
    acquire = rt.provider._acquire

    async def disable_search():
        await acquire()
        rt.provider.cfg = replace(rt.provider.cfg, search_enabled=False)

    monkeypatch.setattr(rt.provider, '_acquire', disable_search)
    try:
        if web:
            with pytest.raises(AccessRevoked):
                await rt.provider.complete_advanced('test', [], QUESTION, web=True)
            assert not calls
        else:
            await rt.provider.complete_advanced('test', [], QUESTION, web=False,
                                                files=(InputFile('pic.png', b'\x89PNG\r\n\x1a\nsample'),))
            assert [route for route, _ in calls] == ['assets', 'chat-with-ai']
            assert calls[1][1]['promptObject']['settings']['webSearchSettings']['webSearch'] is False
    finally:
        await rt.close()


@pytest.mark.parametrize('mode', ['off', 'disabled'])
async def test_unsolicited_search_is_rejected(config_factory, mode):
    rt, calls = service(config_factory, stream=[request(tool())], auto_search_tool_enabled=mode != 'disabled')
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question=QUESTION, web='off' if mode == 'off' else 'auto')
        counted(rt, calls, 1)
        assert 'web_search' not in names(calls[0][1])
        assert not rt.history.items
    finally:
        await rt.close()


@pytest.mark.parametrize('choose', [True, False])
async def test_same_question_with_and_without_valid_search(config_factory, choose):
    response = request(tool()) if choose else answer('web_search({})')
    rt, calls = service(config_factory, stream=[response], metadata=dict(searchContentList=[SOURCE]))
    try:
        reply = await rt.ask(**USER, question=QUESTION)
        counted(rt, calls, 2 if choose else 1)
        route, payload = calls[0]
        assert route == 'completions' and 'web_search' in names(payload)
        assert payload['messages'][-1]['content'] == QUESTION
        if choose:
            route, payload = calls[1]
            assert route == 'chat-with-ai' and payload['promptObject']['settings']['webSearchSettings']['webSearch']
            assert reply.sources == (SOURCE,)
        else:
            assert reply.text == 'web_search({})' and not reply.sources
    finally:
        await rt.close()


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
@pytest.mark.parametrize('attached', [False, True])
async def test_model_search_json_repair_and_source_delivery(config_factory, locale, attached):
    rounds = [] if attached else [request(tool(args=' {\n} '))]
    rt, calls = service(config_factory, stream=rounds + [answer('{"ok":true}')], history_enabled=True,
                        text='bad json', metadata=dict(searchContentList=[SOURCE]), ui_locale=locale)
    try:
        reply = await rt.ask(**USER, question=QUESTION, web='on' if attached else 'auto', json_output=True,
                             files=(InputFile('note.txt', b'weather latest'),) if attached else ())
        counted(rt, calls, 2 if attached else 3)
        expected = ([] if attached else ['completions']) + ['chat-with-ai', 'completions']
        assert [route for route, _ in calls] == expected
        prompt = calls[-2][1]['promptObject']
        assert ('weather latest' in prompt['prompt']) is attached
        assert not rt.history.items
        assert prompt['settings']['webSearchSettings']['webSearch'] is True
        assert 'web requested: True' in prompt['prompt'] and 'search requested False' not in prompt['prompt']
        assert not names(calls[-1][1])
        contents, attachments = render_reply(rt.cfg, reply, json_output=True)
        files = dict(attachments)
        assert json.loads(files['answer.json']) == {'ok': True}
        assert json.loads(files['search-sources.json'])['urls'] == [SOURCE]
        assert ('搜尋來源' if locale == 'zh-TW' else 'search sources') in '\n'.join(contents)
    finally:
        await rt.close()


@pytest.mark.parametrize('mode', ['auto', 'off', 'on'])
async def test_remote_file_has_only_explicit_search(config_factory, mode):
    rt, calls = service(config_factory)
    try:
        await rt.ask(**USER, question=QUESTION, web=mode,
                     files=(InputFile('pic.png', b'\x89PNG\r\n\x1a\nexample'),))
        counted(rt, calls, 2)
        assert [route for route, _ in calls] == ['assets', 'chat-with-ai']
        prompt = calls[1][1]['promptObject']
        assert prompt['settings']['webSearchSettings']['webSearch'] is (mode == 'on')
        assert prompt['attachments']['images'] == ['image-ref']
    finally:
        await rt.close()


@pytest.mark.parametrize('kind', ['slash', 'mention', 'reply', 'quote'])
async def test_discord_context_and_history_never_force_search(config_factory, monkeypatch, kind):
    if kind != 'slash':
        fake_discord(monkeypatch)
    rt, calls = service(config_factory, stream=[answer()], message_content_intent=True, reply_to_bot_enabled=True,
                        reply_context_enabled=True, public_default=True, history_enabled=True)
    client = build_client(rt.cfg, rt)
    try:
        rt.history.add((101, 202, 303, False), 'weather_latest', 'web_search({})')
        rt.history.add((101, 202, 303, True), 'private_old', 'private_only')
        if kind == 'slash':
            event = interaction()
            await submit(client, event, question=QUESTION)
            assert 'Mock answer' in event.edit_original_response.await_args.kwargs['content']
        else:
            msg = Message(content=('' if kind == 'reply' else '<@999> ') + QUESTION, mentioned=kind != 'reply')
            if kind in ('reply', 'quote'):
                reference(msg, uid=999 if kind == 'reply' else 717, bot=kind == 'reply', text='quoted_weather')
            await client.on_message(msg)
            assert 'Mock answer' in msg.original.edit.await_args.kwargs['content']
        counted(rt, calls, 1)
        route, payload = calls[0]
        assert route == 'completions'
        assert ('web_search' in names(payload)) is (kind in ('slash', 'mention'))
        sent = [item['content'] for item in payload['messages']]
        assert 'private_only' not in str(sent)
        if kind in ('reply', 'quote'):
            assert len(sent) == 2 and 'quoted_weather' in sent[-1]
            assert 'weather_latest' not in str(sent) and not names(payload)
        else:
            assert sent[1:3] == ['weather_latest', 'web_search({})']
        public = [item.content for item in rt.history.get((101, 202, 303, False))]
        private = [item.content for item in rt.history.get((101, 202, 303, True))]
        assert private == ['private_old', 'private_only']
        assert public[:2] == ['weather_latest', 'web_search({})']
        if kind in ('reply', 'quote'):
            assert public == ['weather_latest', 'web_search({})']
        else:
            assert len(public) == 4 and public[-1] == 'Mock answer' and public[-2].startswith(QUESTION)
            assert 'quoted_weather' not in public[-2]
    finally:
        await client.close()


async def test_page_selection_search_conflict_and_independent_read(config_factory, monkeypatch):
    rt, calls = service(config_factory, stream=[selection(), answer()], model='qwen3.7-flash', url_read_enabled=True)
    fetch = AsyncMock(return_value=(LinkResult('example.org', 'html', 'Sample'),))
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    question = '最新消息 https://example.org/weather'
    try:
        with pytest.raises(RequestError):
            await rt.ask(**USER, question=question, read_links=True, web='on')
        fetch.assert_not_awaited()
        assert rt.quota.counts(303) == (0, 0) and not rt._last and not calls
        await rt.ask(**USER, question=question, auto_links=True)
        counted(rt, calls, 2)
        assert names(calls[0][1]) == {'read_public_links'}
        assert not names(calls[1][1]) and not rt.history.items
        fetch.assert_awaited_once()
    finally:
        await rt.close()
