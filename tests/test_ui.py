"""Localized transport and safe provider diagnostics, without actual service calls."""
import csv
import io
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie.config import Config
from botmenagerie.discord_bot import build_client, render_reply, visible_hint
from botmenagerie.providers import ProviderError, Reply, create_provider
from botmenagerie.runtime import Runtime, Quota, RequestError
from botmenagerie.ui import parse_ui_locale, provider_failure, provider_error_text, validation_text
from botmenagerie.usage_meter import Ledger, format_report
from test_parity import fake_discord, FakeProvider, Message, make_env
from test_usage_meter import NOW, add


def test_ui_defaults_and_independent_output_locale(tmp_path):
    env = make_env(tmp_path)
    cfg = Config.from_env(env, root=tmp_path)
    assert (cfg.ui_locale, cfg.output_locale) == ('zh-TW', 'none')
    cfg = Config.from_env(env | {'UI_LOCALE': 'en', 'OUTPUT_LOCALE': 'zh-TW'}, root=tmp_path)
    assert (cfg.ui_locale, cfg.output_locale) == ('en', 'zh-TW')
    assert parse_ui_locale('ZH-tw') == 'zh-TW'
    with pytest.raises(ValueError, match='UI_LOCALE'):
        Config.from_env(env | {'UI_LOCALE': 'unknown'}, root=tmp_path)


@pytest.mark.parametrize('message,expected,status', [
    ('Provider HTTP 429', 'rate_limit', 429),
    ('Provider HTTP 402', 'payment', 402),
    ('Provider HTTP 401', 'auth', 401),
    ('1min.AI HTTP 403', 'auth', 403),
    ('Provider HTTP 404', 'bad_request', 404),
    ('Provider HTTP 503', 'unavailable', 503),
    ('Provider HTTP 408', 'timeout', 408),
    ('Provider local request rate exceeded', 'local_rate', None),
    ('Output limit reached before visible text was returned', 'empty_length', None),
    ('Provider returned an empty response', 'empty', None),
    ('Model did not return a valid JSON object', 'invalid_json', None),
    ('Unexpected chat/completions response', 'incomplete', None),
    ('Provider HTTP 429 secret body', 'unknown', None),
    ('secret-token arbitrary upstream body', 'unknown', None),
])
def test_provider_error_classification(message, expected, status):
    error = ProviderError(message)
    assert provider_failure(error) == (expected, status)
    for loc in ('zh-TW', 'en'):
        text = provider_error_text(error, loc)
        assert 'secret' not in text and 'arbitrary' not in text
        assert ('不會自動重送' if loc == 'zh-TW' else 'No automatic retry.') in text


@pytest.mark.asyncio
@pytest.mark.parametrize('kind,expected', [('timeout', 'timeout'), ('network', 'network'), ('length', 'empty_length'), ('http', 'rate_limit')])
async def test_real_adapter_diagnostic_without_retry(config_factory, kind, expected):
    cfg = config_factory('openai_compatible', model='@cf/zai-org/glm-4.7-flash')
    calls = []
    def handler(req):
        calls.append(req.method)
        if kind == 'timeout':
            raise httpx.ReadTimeout('secret URL')
        if kind == 'network':
            raise httpx.ConnectError('secret URL')
        if kind == 'http':
            return httpx.Response(429, json={'error': 'secret body'})
        return httpx.Response(200, json={'choices': [{'finish_reason': 'length', 'message': {'content': '', 'reasoning_content': 'secret reasoning'}}], 'usage': {'prompt_tokens': 5, 'completion_tokens': 100, 'total_tokens': 105}})
    p = create_provider(cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    runtime = Runtime(cfg, p, quota=Quota(':memory:'))
    try:
        with pytest.raises(ProviderError) as err:
            await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=True, question='example')
        assert provider_failure(err.value)[0] == expected
        assert len(calls) == 1
        report = runtime.usage_meter.report()
        assert report['calls'] == 1 and report['groups'][0][1] == cfg.model
        if kind == 'length':
            assert report['metrics']['total_tokens']['sum'] == 105
        assert 'secret' not in provider_error_text(err.value, 'zh-TW')
    finally:
        await runtime.close()


def test_cloudflare_model_label_and_privacy():
    l = Ledger(':memory:', clock=lambda: NOW)
    models = ['@cf/zai-org/glm-4.7-flash', '@cf/qwen/qwen3-30b-a3b-fp8', '@person', '@cf/org/model?key=secret', '@cf/https://private.invalid', '=formula', 'sk-secret-key', '@cf/org/' + 'a'*130]
    try:
        for model in models:
            add(l, (1, 2, 3, 0, None), provider='openai_compatible', model=model)
        report = l.report(1, True)
        rows = list(csv.DictReader(io.StringIO(report['csv'].decode('utf-8-sig'))))
        names = {r['model'] for r in rows}
        assert names == {"'"+models[0], "'"+models[1], 'redacted-model'}
        assert {r[0] for r in l.db.execute('SELECT DISTINCT model FROM meter_calls')} == {*models[:2], 'redacted-model'}
        assert b'secret' not in report['csv'] and b'private.invalid' not in report['csv']
        assert report['calls'] == len(models)
        assert report['metrics']['total_tokens']['sum'] == 3*len(models)
        # Previously redacted records are never reattributed to a guessed model.
        assert sum(r['calls'] == '6' and r['model'] == 'redacted-model' for r in rows) == 1
        l.question('openai_compatible', models[0])
        question = next(r for r in csv.DictReader(io.StringIO(l.report(1, True)['csv'].decode('utf-8-sig'))) if r['record_type'] == 'questions')
        assert question['model'] == "'" + models[0]
        assert '@cf/' in format_report(report, zh=True, detailed=True)
    finally:
        l.close()


def test_localized_validation_and_render(config):
    cfg = replace(config, ui_locale='zh-TW')
    assert '無法' in validation_text(RequestError('arbitrary secret'), cfg.ui_locale)
    assert 'secret' not in validation_text(RequestError('arbitrary secret'), cfg.ui_locale)
    assert '6000' in validation_text(RequestError('Question must be 1..6000 characters'), cfg.ui_locale)
    assert '輸出上限' in render_reply(cfg, Reply('hello', truncated=True))[0][0]
    parts, attachments = render_reply(cfg, Reply('{"软件":"频道里"}'), json_output=True)
    assert '合法 JSON' in parts[0] and attachments[0][1].decode() == '{"软件":"频道里"}'
    m = Message(cid=909)
    assert '等你' in visible_hint(cfg, m.guild, 909, m.author)
    cfg = replace(cfg, wrong_channel_hint_template='{bot_name} — {channel}')
    assert visible_hint(cfg, m.guild, 909, m.author) == f'{cfg.bot_name} — <#202>'


@pytest.mark.asyncio
async def test_zh_ui_commands_and_mentions(config, monkeypatch):
    fake_discord(monkeypatch)
    cfg = replace(config, ui_locale='zh-TW', cooldown_seconds=0, model='@cf/zai-org/glm-4.7-flash')
    p = FakeProvider()
    r = Runtime(cfg, p, quota=Quota(':memory:'))
    client = build_client(cfg, r)
    try:
        msg = Message()
        await client.on_message(msg)
        assert '正在思考' in msg.reply.await_args.args[0]
        assert 'answer' in msg.original.edit.await_args.kwargs['content']
        assert 'read-only extraction' in p.calls[0][0]
        i = NS(guild=msg.guild, guild_id=101, channel_id=202, user=msg.author, response=NS(send_message=AsyncMock(), defer=AsyncMock()), edit_original_response=AsyncMock())
        for cmd, phrase in [('about', '唯讀分析'), ('help', '使用指南'), ('usage', '今日個人'), ('reset', '已清除')]:
            await client.tree.group.commands[cmd](i)
            assert phrase in i.response.send_message.await_args.args[0]
        await client.tree.group.commands['usage_stats'](i, days=1, export=True, detailed=True)
        assert 'API 用量統計' in i.edit_original_response.await_args.kwargs['content']
        assert any(f.filename == 'usage-daily.csv' for f in i.edit_original_response.await_args.kwargs['attachments'])
    finally:
        await r.close()


@pytest.mark.asyncio
async def test_zh_error_from_mention_and_slash(config, monkeypatch, caplog):
    fake_discord(monkeypatch)
    cfg = replace(config, ui_locale='zh-TW', cooldown_seconds=0)
    class Failing(FakeProvider):
        async def complete(self, *args, **kwargs):
            raise ProviderError('Provider HTTP 429')
    r = Runtime(cfg, Failing(), quota=Quota(':memory:'))
    client = build_client(cfg, r)
    try:
        msg = Message()
        await client.on_message(msg)
        text = msg.original.edit.await_args.kwargs['content']
        assert '429' in text and '不會自動重送' in text
        i = NS(guild=msg.guild, guild_id=101, channel_id=202, user=msg.author, response=NS(send_message=AsyncMock(), defer=AsyncMock()), edit_original_response=AsyncMock())
        await client.tree.group.commands['ask'](i, question='hello')
        assert i.edit_original_response.await_args.kwargs['content'] == text
        assert 'code=rate_limit status=429' in caplog.text
    finally:
        await r.close()


@pytest.mark.asyncio
async def test_real_discord_zh_command_descriptions(config):
    discord = pytest.importorskip('discord')
    cfg = replace(config, ui_locale='zh-TW')
    client = build_client(cfg)
    try:
        group = client.tree.get_commands(guild=discord.Object(id=cfg.guild_id))[0]
        assert '指令' in group.description
        ask = next(c for c in group.commands if c.name == 'ask')
        assert '詢問' in ask.description
        assert '問題' in ask.parameters[0].description
        options = {param.name: param for param in ask.parameters}
        assert [v.name for v in options['web'].choices] == ['自動判斷','強制搜尋','不搜尋']
        assert options['read_links'].description == '讀取問題內公開 HTTPS 網頁文字'
    finally:
        await client.close()
