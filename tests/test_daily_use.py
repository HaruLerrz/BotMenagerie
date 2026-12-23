"""Daily-use examples are optional. Validate them without Discord or paid services."""
import asyncio
from dataclasses import replace
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie.config import Config
from botmenagerie.discord_bot import build_client, display_name, _utf16units
from botmenagerie.providers import Capabilities, create_provider
from botmenagerie.runtime import BusyError, Quota, Runtime
from botmenagerie.setup_model import SetupError, behavior_defaults
from botmenagerie.setup_wizard import Session, mena_profile
from test_parity import FakeProvider
from test_slash_visibility import group, interaction


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
@pytest.mark.parametrize('public', [False, True])
@pytest.mark.parametrize('on', [False, True])
@pytest.mark.parametrize('char', ['🪶', '*'])
async def test_bilingual_status_uses_executable_routes_and_never_generates(config, locale, public, on, char):
    cfg = replace(config, command_group='a'*32, bot_name=char*64, model=char*120,
                  public_default=public, about_public=not public, ui_locale=locale,
                  history_ttl_seconds=604800, history_enabled=on,
                  message_content_intent=on, reply_to_bot_enabled=on, reply_context_enabled=on,
                  tool_max_rounds=3 if on else 0, url_read_enabled=True, extra_enabled=True)
    fake = FakeProvider()
    fake.capabilities = Capabilities(text=True, interactive_text=True, tools=True, web_search=True,
                                     streaming=True, model_requested_search=True, link_tool=True)
    # Flags are insufficient for an incomplete adapter.
    if on:
        fake.complete_interactive = AsyncMock()
        fake.complete_advanced = AsyncMock()
        fake.complete_links = AsyncMock()
    rt = Runtime(cfg, fake, quota=Quota(':memory:'))
    client = build_client(cfg, rt)
    prefix = '/' + cfg.command_group
    zh = locale == 'zh-TW'
    try:
        commands = group(client)
        for key in ('help', 'about'):
            i = interaction()
            await commands.get_command(key).callback(i)
            i.response.send_message.assert_awaited_once()
            result = i.response.send_message.await_args
            body = result.args[0]
            assert result.kwargs['ephemeral'] is (True if key == 'help' else public)
            assert not result.kwargs['allowed_mentions'].everyone
            assert display_name(cfg.bot_name) in body and prefix + ' help' in body
            assert _utf16units(body) < 2000
            assert ('模型選擇網址：' + ('開啟' if on else '停用') if zh else
                    'Model link selection ' + ('enabled' if on else 'disabled')) in body
            assert ('本機工具：' + ('開啟' if on else '停用') if zh else
                    'local tools: ' + ('enabled' if on else 'disabled')) in body
            assert ('網路搜尋：' + ('開啟' if on else '停用') if zh else
                    'web search: ' + ('enabled' if on else 'disabled')) in body
            if key == 'about':
                assert cfg.provider in body and display_name(cfg.model[:64]) in body
                assert ('實測' if zh else 'live') in body
            else:
                for command in commands.commands:
                    assert prefix + ' ' + command.name in body
                assert f'public={str(public).lower()}' in body
                assert 'public=true' in body and 'public=false' in body
                assert ('預設' if zh else 'default') in body
                assert ('受管理' if zh else 'managed role') in body
                assert ('重新附' if zh else 'reattach') in body
                assert ('不帶入舊對話' if zh else 'skip history') in body
                assert ('實際搜尋' if zh else 'actual searches') in body and 'web=on' in body
                assert ('重啟' if zh else 'restart') in body
                assert ('604800' in body) is on
                assert ('read_links=true' in body and 'auto/on/off' in body and 'json_output' in body)
                assert 'Use attachments, search, YouTube and JSON separately' not in body
                assert '請分開使用附件、搜尋、YouTube 和 JSON' not in body
        assert [c.name for c in commands.commands] == ['ask', 'reset', 'usage', 'usage_stats', 'help', 'about']
        assert not fake.calls and not rt.history.items and rt.quota.counts(303) == (0, 0)
        if on:
            for operation in (fake.complete_interactive, fake.complete_advanced, fake.complete_links):
                operation.assert_not_awaited()
    finally:
        await client.close()


FACTORY = {'MAX_OUTPUT_TOKENS': '2048', 'MAX_CONCURRENT': '3', 'HISTORY_TURNS': '20', 'HISTORY_CHARS': '35000'}
HIGH = dict(zip(FACTORY, ('16384', '5', '30', '60000')))


def high_profile(tmp_path):
    (tmp_path / 'persona.txt').write_text('Synthetic', encoding='utf-8')
    raw = ('DISCORD_TOKEN=fixture\nAPI_KEY=fixture\nMODEL=synthetic\nOWNER_USER_ID=1\n'
           'GUILDS_JSON=[{"guild_id":101,"channel_ids":[202],"allow_members":true}]\n')
    (tmp_path / '.env').write_bytes(raw.encode())
    p = mena_profile()
    s = Session(tmp_path, p)
    assert {k: behavior_defaults()[k] for k in HIGH} == FACTORY
    assert {k: s.value(k) for k in HIGH} == FACTORY
    for key, val in HIGH.items():
        s.set(key, val)
        s.save(apply=True)
        s = Session(tmp_path, p)
        assert s.value(key) == val
    assert {k: s.value(k) for k in HIGH} == HIGH
    assert len(s.backup_records('env')) == 4
    return s


async def test_opt_in_capacity_roundtrip_through_real_runtime_and_mock_transport(tmp_path):
    s = high_profile(tmp_path)
    cfg = Config.from_env(s.document.values(), root=tmp_path)
    assert (cfg.max_output_tokens, cfg.max_concurrent, cfg.history_turns, cfg.history_chars) == (16384, 5, 30, 60000)
    started, release = asyncio.Event(), asyncio.Event()
    requests = []

    async def handler(request):
        requests.append(json.loads(request.content))
        if len(requests) == 5:
            started.set()
        await release.wait()
        return httpx.Response(200, json={'choices': [{'message': {'content': 'done'}, 'finish_reason': 'stop'}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        rt = Runtime(cfg, create_provider(cfg, client=client))
        opts = dict(guild_id=101, channel_id=202, private=True, question='synthetic')
        tasks = [asyncio.create_task(rt.ask(user_id=i, **opts)) for i in range(1, 6)]
        try:
            await asyncio.wait_for(started.wait(), 10)
            with pytest.raises(BusyError):
                await rt.ask(user_id=6, **opts)
            assert len(requests) == 5 and all(r['max_completion_tokens'] == 16384 for r in requests)
            assert rt.quota.counts(6) == (0, 5)
            release.set()
            assert [r.text for r in await asyncio.gather(*tasks)] == ['done']*5
            assert not rt._active
            assert (await rt.ask(user_id=6, **opts)).text == 'done'
            key = (101, 202, 99, True)
            for i in range(31):
                rt.history.add(key, str(i), 'x')
            data = rt.history.get(key)
            assert len(data) == 60 and data[0].content == '1'
            rt.history.add(key, 'a' * 30000, 'b' * 30000)
            assert sum(len(m.content) for m in rt.history.get(key)) == 60000
            rt.history.add(key, 'q', 'r')
            assert [m.content for m in rt.history.get(key)] == ['q', 'r']
            rt.history.add(key, 'a', 'b' * 60000)
            assert not rt.history.get(key)
        finally:
            release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
            await rt.close()


@pytest.mark.parametrize('key,val', list(zip(HIGH, ('32769', '21', '101', '90001'))))
def test_resource_ceilings_still_apply(tmp_path, key, val):
    s = high_profile(tmp_path)
    before = s.path.read_bytes()
    s.set(key, val)
    with pytest.raises(SetupError, match=key):
        s.save(apply=True)
    assert s.path.read_bytes() == before


async def test_options_cannot_invent_provider_calls(config):
    fake = FakeProvider()
    fake.capabilities = Capabilities(tools=True, interactive_text=True, images=True, web_search=True)
    rt = Runtime(config, fake, quota=Quota(':memory:'))
    client = build_client(config, rt)
    try:
        i = interaction()
        await group(client).get_command('about').callback(i)
        body = i.response.send_message.await_args.args[0]
        assert not rt.features.tools and not rt.features.images and not rt.features.search
        assert all(label + ': disabled' in body for label in ('local tools', 'images', 'web search'))
        assert not fake.calls
    finally:
        await client.close()


@pytest.mark.parametrize('lang', ['en', 'zh-TW'])
def test_largest_help_fits_even_with_unavailable_features(config, lang):
    from botmenagerie.discord_guide import help_text
    from botmenagerie.runtime import Features
    from dataclasses import fields
    cfg = replace(config, command_group='x'*32, bot_name='@'*64, public_default=False, about_public=False,
                  ui_locale=lang, history_ttl_seconds=604800, history_enabled=True, threads_enabled=False,
                  reply_context_enabled=False, message_content_intent=False)
    body = help_text(cfg, Features(**{f.name: False for f in fields(Features)}))
    assert _utf16units(body) < 2000
    assert '@'*2 not in body
