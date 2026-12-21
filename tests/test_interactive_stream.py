"""Ordinary SSE accepts a complete stop-terminated tool, never a partial call."""
import json
from dataclasses import replace
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie.discord_bot import _utf16units, render_reply
from botmenagerie.output import TextNormalizer
from botmenagerie.providers import ProviderError, Reply, create_provider
from botmenagerie.runtime import Quota, Runtime
from botmenagerie.ui import provider_error_text, provider_failure
from link_fixtures import USER, answer
from test_parity import delta, sse
from test_search_modes import service


def fragment(index=0, ident='clock', name='current_time', args='{}'):
    return dict(index=index, id=ident, type='function', function=dict(name=name, arguments=args))


def tools(*parts, finish='tool_calls'):
    return delta(dict(tool_calls=list(parts)), finish)


@pytest.mark.parametrize('finish', ['tool_calls', 'stop'])
async def test_complete_ordinary_call_with_tail(config_factory, finish):
    events = [tools(fragment(args='{'), finish=None),
              tools(dict(index=0, function=dict(arguments='}')), finish=finish)]
    rt, sent = service(config_factory, stream=[sse(events), answer('done')])
    try:
        result = await rt.ask(**USER, question='clock')
        assert result.text == 'done' and len(sent) == 2
        assert sent[1][1]['messages'][-1]['tool_call_id'] == 'clock'
    finally:
        await rt.close()


@pytest.mark.parametrize('events', [
    [tools(fragment(), finish='length')], [tools(fragment(), finish=None)],
    [tools(fragment(name='shell'), finish='stop')], [tools(fragment(args='{"extra":1}'), finish='stop')],
    [tools(fragment(args='{'), finish='stop')], [tools(fragment(ident=''), finish='stop')],
    [tools(fragment(name='calculator', args='{"expression":false}'), finish='stop')],
    [tools(fragment(ident='same'), fragment(1, 'same'))],
    [tools(fragment(), fragment())], [tools(fragment(index=1))], [tools(fragment(index=True))],
    [tools(fragment(ident='bad id'))], [tools(fragment(ident=7))],
    [tools(fragment(), *([dict(index=0, function=dict(arguments=''))] * 8))],
    [tools(fragment() | {'type': 'invalid'})], [tools(fragment() | {'function': None})],
    [tools(fragment(), dict(index=0, function=dict(arguments=False)))],
    [tools(fragment(), dict(index=0, id='another', function=dict(arguments='')))],
    [tools(fragment(), dict(index=0, function=dict(name='', arguments='')))],
    [delta({'content': 'draft'}, 'stop'), delta({}, 'stop')],
    [delta({'content': 'draft'}, 'stop'), delta({'content': 'more'})],
    [delta({'tool_calls': {}, 'content': 'draft'}, 'stop')],
    [delta({'role': 'user', 'content': 'draft'}, 'stop')],
    [delta({'function_call': {}, 'content': 'draft'}, 'stop')],
    [dict(choices=[dict(index=False, delta=dict(content='text'), finish_reason='stop')])],
    [dict(choices=[dict(index=0, delta=[], finish_reason=None)]), delta({'content': 'x'}, 'stop')],
    [dict(choices=[], usage='bad'), delta({'content': 'x'}, 'stop')],
    [dict(choices=[]), delta({'content': 'x'}, 'stop')],
])
async def test_invalid_stream_never_dispatches_a_second_round(config_factory, events):
    rt, sent = service(config_factory, stream=[sse(events), answer()])
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question='clock')
        assert len(sent) == 1 and not rt.history.items
    finally:
        await rt.close()


@pytest.mark.parametrize('reason', ['duplicate', 'round_limit'])
async def test_reject_reused_id_and_over_budget(config_factory, reason):
    frames = [sse([tools(fragment())]), sse([tools(fragment(ident='clock' if reason == 'duplicate' else 'next'))])]
    rt, sent = service(config_factory, stream=frames + [answer()], tool_max_rounds=2 if reason == 'duplicate' else 1)
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question='clock')
        assert len(sent) == 2 and not rt.history.items
    finally:
        await rt.close()


@pytest.mark.parametrize('reason', ['events', 'total', 'single', 'duplicate_key', 'double_end', 'missing_end'])
async def test_wire_bounds(config_factory, reason):
    end = 'data: ' + json.dumps(delta({'content': 'text'}, 'stop')) + '\n'
    done = 'data: [DONE]\n'
    head = ''
    if reason == 'events':
        head = ('data: ' + json.dumps(delta({})) + '\n') * 50000
    if reason == 'total':
        head = (':' + 'a' * 999999 + '\n') * 16
    if reason == 'single':
        head = ':' + 'a' * 1000005 + '\n'
    if reason == 'duplicate_key':
        end = end.replace('"stop"', '"length","finish_reason":"stop"')
    wire = (head + end + done * (2 if reason == 'double_end' else 0 if reason == 'missing_end' else 1))
    rt, sent = service(config_factory, stream=[httpx.Response(200, content=wire.encode())])
    try:
        with pytest.raises(ProviderError):
            await rt.ask(**USER, question='test')
        assert len(sent) == 1 and not rt.history.items
    finally:
        await rt.close()


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
@pytest.mark.parametrize('content', ['', '   ', 'visible'])
async def test_stream_output_limit(config_factory, locale, content):
    rt, sent = service(config_factory, stream=[sse([delta({'content': content}, 'length')])], ui_locale=locale)
    try:
        if content.strip():
            result = await rt.ask(**USER, question='example')
            assert result.truncated and result.text == content
            assert ('可追問' if locale == 'zh-TW' else 'continue') in render_reply(rt.cfg, result)[0][0]
        else:
            with pytest.raises(ProviderError) as error:
                await rt.ask(**USER, question='example')
            assert provider_failure(error.value)[0] == 'empty_length'
            assert ('輸出上限' if locale == 'zh-TW' else 'Output limit') in provider_error_text(error.value, locale)
        assert len(sent) == 1
    finally:
        await rt.close()


@pytest.mark.parametrize('provider,data', [
    ('anthropic', dict(content=[], stop_reason='max_tokens')),
    ('gemini', dict(candidates=[dict(content=dict(parts=[]), finishReason='MAX_TOKENS')])),
    ('bedrock', dict(output=dict(message=dict(content=[])), stopReason='max_tokens')),
])
async def test_empty_nonstream_limits(config_factory, provider, data):
    cfg = config_factory(provider, aws_region='us-east-1')
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=data)))

    class Bedrock:
        def converse(self, **kwargs):
            return data

    rt = Runtime(cfg, create_provider(cfg, client=client, bedrock_client=Bedrock()), quota=Quota(':memory:'))
    try:
        with pytest.raises(ProviderError) as error:
            await rt.ask(**USER, question='example')
        assert provider_failure(error.value)[0] == 'empty_length'
    finally:
        await rt.close()
        await client.aclose()


async def test_no_tool_or_json_preview(config_factory):
    event = tools(fragment())
    event['choices'][0]['delta']['content'] = '{"draft":'
    rt, sent = service(config_factory, stream=[sse([event]), answer('{"ok":true}')])
    progress = AsyncMock()
    try:
        await rt.ask(**USER, question='example', progress=progress)
        progress.assert_not_awaited()
        assert len(sent) == 2
    finally:
        await rt.close()


def test_real_conversion_and_utf16_file_fallback(config):
    cfg = replace(config, bot_name='简体', output_terms=(('程序', '程式'),),
                  output_locale='zh-TW', prose_cleanup_enabled=True, reply_chunk_units=200)
    norm = TextNormalizer(cfg)
    literal = 'https://example.org/软件 ' + chr(96) + '软件' + chr(96)
    assert norm.normalize('简体 程序 软件!!!! ' + literal) == '简体 程式 軟體！ ' + literal
    raw = '{"软件":"程序!!!!"}'
    assert norm.normalize(raw) == norm.normalize(raw, json_output=True) == raw
    fence = chr(96) * 3
    code = fence + 'py\nprint("软件")\n' + fence + '\n'
    text = ('🦜' * 99 + '\n') + code + ('🦜' * 98)
    assert norm.normalize(text) == text
    parts, files = render_reply(cfg, Reply(text))
    assert len(parts) == 3 and not files
    assert ''.join(part.split('\n', 1)[1] for part in parts) == text
    assert all(_utf16units(part) <= 2000 and part.count(fence) in (0, 2) for part in parts)
    assert render_reply(replace(cfg, reply_max_parts=2), Reply(text))[1] == [('answer.txt', text.encode())]


async def test_zero_preview_still_signals_status_without_prose(config_factory):
    events = [delta({'content': 'first'}), delta({'content': ' second'}, 'stop')]
    rt, sent = service(config_factory, stream=[sse(events)], progress_preview_chars=0)
    progress = AsyncMock()
    try:
        result = await rt.ask(**USER, question='prompt', progress=progress)
        assert result.text == 'first second' and len(sent) == 1
        progress.assert_awaited_once_with('')
    finally:
        await rt.close()
