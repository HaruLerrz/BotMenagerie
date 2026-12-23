"""Provider control fields must be validated before any follow-up."""
from dataclasses import replace
from unittest.mock import patch

import httpx
import pytest

from botmenagerie import onemin, runtime
from botmenagerie.runtime import Quota, Runtime
from botmenagerie.providers import ProviderError, Reply
from botmenagerie.public_links import LinkResult
from link_fixtures import USER, answer, declaration
from test_external_isolation import KEY, FILE, OUT, OLD, Interactive, previous, counts
from test_native_media import make_adapter, mock_response
from test_parity import delta, sse
from test_search_modes import service


INVALID_FIELDS = [{'tool_calls': {}}, {'tool_calls': False}, {'tool_calls': [{'name': 'web_search'}]},
                  {'function_call': {'name': 'web_search', 'arguments': '{}'}}]


@pytest.mark.parametrize('bad', INVALID_FIELDS)
@pytest.mark.parametrize('route', ['chat', 'file', 'selection', 'usage'])
async def test_unexpected_stream_controls(config_factory, bad, route):
    select = route == 'selection'
    if select:
        event = delta({'tool_calls': [declaration('{"indices":[1]}')]}, 'tool_calls')
    else:
        event = delta({'content': OUT}, 'stop')
    parts = [event, dict(choices=[], usage={}, **bad)] if route == 'usage' else [dict(event, **bad)]
    rt, calls = service(config_factory, stream=[sse(parts), answer('{"ok":true}')],
                        model='qwen3.7-flash', url_read_enabled=True)
    try:
        before = previous(rt)
        page = LinkResult('example.org', 'html', 'additional')
        with patch.object(runtime, 'read_public_links', return_value=(page,)) as read, \
                patch.object(onemin, 'run_tool') as execute:
            if select:
                # Readers translate protocol errors into an explicit no-read result.
                reply = await rt.ask(**USER, question='read https://example.org/a', auto_links=True)
                assert reply.text.startswith(('No links were opened.', '本次未讀取網址。'))
                assert 'read_links' in reply.text and OUT not in reply.text
            else:
                with pytest.raises(ProviderError):
                    await rt.ask(**USER, question='read', files=() if route == 'chat' else (FILE,),
                                 json_output=route == 'chat')
            read.assert_not_awaited()
            execute.assert_not_called()
        assert len(calls) == 1 and rt.history.get(KEY) == before
        counts(rt, calls)
    finally:
        await rt.close()


@pytest.mark.parametrize('bad', INVALID_FIELDS)
@pytest.mark.parametrize('layer', ['root', 'record', 'detail'])
async def test_malformed_unified_controls_before_repair(config_factory, bad, layer):
    rt, calls = service(config_factory, stream=[answer('{"ok":true}')])
    try:
        before = previous(rt)
        detail = {'resultObject': [OUT]}
        record = dict(status='SUCCESS', aiRecordDetail=detail)
        data = dict(aiRecord=record)
        {'root': data, 'record': record, 'detail': detail}[layer].update(bad)
        with patch.object(rt.provider.extra.inner, 'post', return_value=httpx.Response(200, json=data)) as post:
            with pytest.raises(ProviderError):
                await rt.ask(**USER, question='read', web='on', files=(FILE,), json_output=True)
            post.assert_awaited_once()
        assert not calls and rt.history.get(KEY) == before
        counts(rt, post.await_args_list)
    finally:
        await rt.close()


@pytest.mark.parametrize('bad', INVALID_FIELDS)
@pytest.mark.parametrize('layer', ['root', 'choice', 'message'])
async def test_unexpected_nonstream_controls(config_factory, bad, layer):
    sent = []
    data = mock_response('openai', OUT)
    choice = data['choices'][0]
    {'root': data, 'choice': choice, 'message': choice['message']}[layer].update(bad)
    cfg, adapter = make_adapter(config_factory, 'openai', sent, response=data)
    rt = Runtime(cfg, adapter, quota=Quota(':memory:'))
    try:
        before = previous(rt)
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question='read', files=(FILE,))
        assert len(sent) == 1 and rt.history.get(KEY) == before and OLD not in str(sent)
        counts(rt, sent)
    finally:
        await rt.close()


async def test_duplicate_control_cannot_trigger_json_repair(config_factory):
    rt, calls = service(config_factory, stream=[answer('{"ok":true}')])
    try:
        before = previous(rt)
        raw = ('{"aiRecord":{"status":"SUCCESS","aiRecordDetail":{"tool_calls":[{"name":"web_search"}],'
               '"tool_calls":[],"resultObject":["' + OUT + '"]}}}')
        with patch.object(rt.provider.extra.inner, 'post', return_value=httpx.Response(200, content=raw.encode())) as post:
            with pytest.raises(ProviderError):
                await rt.ask(**USER, question='read', web='on', files=(FILE,), json_output=True)
            post.assert_awaited_once()
        assert not calls and rt.history.get(KEY) == before
        counts(rt, post.await_args_list)
    finally:
        await rt.close()


async def test_interactive_only_without_tools_can_still_read_local_files(config_factory):
    adapter = Interactive(tools=False, response=Reply(OUT))
    adapter.complete = None
    adapter.capabilities = replace(adapter.capabilities, model_requested_search=False, web_search=False)
    cfg = config_factory('openai_compatible', cooldown_seconds=0)
    rt = Runtime(cfg, adapter, quota=Quota(':memory:'))
    try:
        before = previous(rt)
        assert rt.features.text and rt.features.local_files
        with patch.object(adapter, 'complete_interactive', wraps=adapter.complete_interactive) as call:
            assert (await rt.ask(**USER, question='read', files=(FILE,))).text == OUT
            assert call.await_args.args[1] == [] and 'file146' in call.await_args.args[2]
            assert not call.await_args.kwargs['auto_web'] and call.await_args.kwargs['progress'] is None
        assert adapter.preflight == adapter.offers == [False]
        assert rt.history.get(KEY) == before
    finally:
        await rt.close()


@pytest.mark.parametrize('field', ['truncated', 'tokens_in', 'tokens_out'])
async def test_log_never_uses_untrusted_metadata(config_factory, caplog, field):
    caplog.set_level('INFO')
    invalid = 'secretRow825' if field == 'truncated' else -173944
    adapter = Interactive(tools=False, response=replace(Reply(OUT), **{field: invalid}))
    rt = Runtime(config_factory('openai_compatible'), adapter, quota=Quota(':memory:'))
    try:
        await rt.ask(**USER, question='read')
        assert 'Generation finished' in caplog.text
        assert str(invalid) not in caplog.text
    finally:
        await rt.close()
