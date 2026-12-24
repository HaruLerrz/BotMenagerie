"""No paid calls; actual OpenCC when installed, otherwise isolated converter contract."""
import json
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
import httpx

from botmenagerie.config import Config
from botmenagerie.output import TextNormalizer, discord_tables, split_discord
from botmenagerie.discord_bot import render_reply, build_client
from botmenagerie.runtime import Runtime, Quota
from botmenagerie.providers import Reply, Capabilities, ProviderError
from botmenagerie.onemin import OneminAdapter
from botmenagerie.web_evidence import web_requested
from botmenagerie.local_tools import calculate
from test_parity import make_env, fake_discord, sse, delta


def simulated_converter(monkeypatch):
    def converter(text):
        return text.replace('软件', '軟體').replace('频道', '頻道').replace('对不起', '對不起').replace('葉', '叶')
    monkeypatch.setattr('botmenagerie.output._load_converter', lambda locale: converter if locale == 'zh-TW' else None)


def output_config(config):
    return replace(config, bot_name='小葉', output_locale='zh-TW',
                   output_terms=(('小叶', '小葉'), ('葉子', '葉子')), discord_table_format=True)


def test_default_no_conversion(config):
    original='软件 频道里 小葉!!!! 💦💦'
    assert TextNormalizer(config).normalize(original) == original


def test_language_alias_preserves_repetitions_literals_and_idempotence(config, monkeypatch):
    simulated_converter(monkeypatch)
    norm=TextNormalizer(output_config(config))
    raw='小叶 小葉 葉子 软件。频道里聊天，对不起对不起!!!! 🌱🌱 💦💦\n`软件 小叶` https://example.invalid/软件 <@123>\n```py\nprint("软件 小叶")\n```\n~~~txt\n频道里'
    expected='小葉 小葉 葉子 軟體。頻道裡聊天，對不起對不起!!!! 🌱🌱 💦💦\n`软件 小叶` https://example.invalid/软件 <@123>\n```py\nprint("软件 小叶")\n```\n~~~txt\n频道里'
    assert norm.normalize(raw)==expected
    assert norm.normalize(expected)==expected
    assert norm.normalize(raw,json_output=True)==raw
    assert norm.normalize('💦')=='💦'


def test_tw_context_is_narrow(config, monkeypatch):
    simulated_converter(monkeypatch)
    norm=TextNormalizer(output_config(config))
    for old,new in [('在频道里，','在頻道裡，'),('頻道里的資料','頻道裡的資料'),('頻道里','頻道裡'),
                    ('里昂、公里、里長、里程、鄰里、道里','里昂、公里、里長、里程、鄰里、道里'),
                    ('頻道里長、頻道里程','頻道里長、頻道里程')]:
        assert norm.normalize(old)==new


def test_real_opencc_when_available(config):
    pytest.importorskip('opencc')
    norm=TextNormalizer(output_config(config))
    assert norm.normalize('不会公开显示在频道里，软件。')=='不會公開顯示在頻道裡，軟體。'
    assert norm.normalize('頻道里，`软件` https://example.invalid/软件')=='頻道裡，`软件` https://example.invalid/软件'


@pytest.mark.parametrize('key,value', [
    ('OUTPUT_LOCALE','invalid'), ('OUTPUT_TERMS_JSON','[]'), ('OUTPUT_TERMS_JSON','{"x":"y","x":"z"}'),
    ('OUTPUT_TERMS_JSON','{"x":"y","y":"z"}'), ('OUTPUT_TERMS_JSON','{"x":""}'),
    ('DISCORD_TABLE_FORMAT','maybe'), ('ONEMIN_MODEL_CHECK_ENABLED','maybe'),
])
def test_invalid_output_settings(tmp_path,key,value):
    with pytest.raises(ValueError): Config.from_env(make_env(tmp_path)|{key:value},root=tmp_path)


@pytest.mark.parametrize('key,value', [
    ('COLLAPSE_EMOJI_JSON', '["🌱","🌱"]'), ('REMOVE_EMOJI_JSON', '[3]'),
    ('PROSE_CLEANUP_ENABLED', 'maybe'),
])
def test_unregistered_output_settings_are_inert(tmp_path, key, value):
    env = make_env(tmp_path)
    cfg = Config.from_env(env | {key: value}, root=tmp_path)
    assert cfg == Config.from_env(env, root=tmp_path)
    raw = '請不要合併。對不起對不起!!!! 🌱🌱 💦💦'
    assert TextNormalizer(cfg).normalize(raw) == raw


def test_literal_terms_without_locale(tmp_path):
    cfg=Config.from_env(make_env(tmp_path)|{'BOT_NAME':'Ann','OUTPUT_TERMS_JSON':'{"Anne":"Ann"}'},root=tmp_path)
    assert TextNormalizer(cfg).normalize('Anne Annual `Anne` Ann')=='Ann Annual `Anne` Ann'


def test_table_conversion_and_code_protection(config):
    text='| Kind | Value |\n| --- | :---: |\n| Code | `a|b` |\n| Escape | x\\|y |\n'
    rendered=discord_tables(text)
    assert 'Kind: Code' in rendered and 'Value: `a|b`' in rendered and r'x\|y' in rendered
    fenced='```md\n'+text+'```\n'; assert discord_tables(fenced)==fenced
    bad='| A | B |\n| not | a separator |\n'; assert discord_tables(bad)==bad
    cfg=replace(config,discord_table_format=True)
    parts,files=render_reply(cfg,Reply(text)); assert not files and 'Kind: Code' in parts[0]
    parts,files=render_reply(replace(cfg,discord_table_format=False),Reply(text)); assert text in parts[0]
    raw='{"table":"| A | B |","软件":"频 道"}'
    assert render_reply(cfg,Reply(raw),json_output=True)[1]==[('answer.json',raw.encode())]


def test_fence_safe_chunks_and_attachment(config):
    code='```py\n'+'x'*90+'\n```\n'
    text='intro\n'+code+'z'*100+'\n'+code
    chunks=split_discord(text,130,8)
    assert ''.join(chunks)==text and all(c.count('```') in (0,2) for c in chunks)
    assert split_discord('~~~py\nprint(1)',200,8)==['~~~py\nprint(1)\n~~~']
    cfg=replace(config,discord_table_format=True,reply_chunk_units=200)
    long='| A | B |\n| --- | --- |\n| x | '+'y'*300+' |'
    parts,files=render_reply(cfg,Reply(long)); assert files==[('answer.txt',long.encode())]


@pytest.mark.asyncio
async def test_runtime_normalizes_preview_final_history_and_preserves_metadata(config,monkeypatch):
    simulated_converter(monkeypatch)
    cfg=output_config(config)
    cfg=replace(cfg,cooldown_seconds=0)
    previews=[]
    async def progress(s): previews.append(s)
    class Adapter:
        capabilities=Capabilities(interactive_text=True, streaming=True)
        async def complete_interactive(self,system,history,question,*,auto_web,json_output,progress):
            assert 'Service capabilities' in system
            if json_output:
                assert progress is None
                return Reply('{"软件":"频道里!!!!"}',tokens_out=4)
            assert progress is not None
            await progress('频道里，软件!!!!')
            return Reply('频道里，软件!!!!',tokens_in=3,tokens_out=5,truncated=True)
        async def close(self): pass
    r=Runtime(cfg,Adapter(),quota=Quota(':memory:'))
    args=dict(guild_id=101,channel_id=202,user_id=303,private=False,question='hi',progress=progress)
    try:
        reply=await r.ask(**args)
        assert reply.text=='頻道裡，軟體!!!!' and reply.tokens_in==3 and reply.tokens_out==5 and reply.truncated
        assert previews==[reply.text]
        assert r.history.get((101,202,303,False))[-1].content==reply.text
        raw=(await r.ask(**(args|{'json_output':True}))).text
        assert raw=='{"软件":"频道里!!!!"}' and len(previews)==1
        assert r.history.get((101,202,303,False))[-1].content==raw
    finally: await r.close()


@pytest.mark.asyncio
async def test_onemin_model_check_before_command_sync(config_factory,monkeypatch):
    fake_discord(monkeypatch)
    cfg=config_factory('onemin',onemin_model_check_enabled=True)
    events=[]
    def handler(request):
        events.append(request.method)
        assert request.url.path.endswith('/models') and request.headers['Authorization']=='Bearer fake-test-token'
        return httpx.Response(200,json={'data':[{'id':cfg.model}]})
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    r=Runtime(cfg,p,quota=Quota(':memory:')); bot=build_client(cfg,r)
    try:
        await bot.setup_hook(); assert events==['GET'] and bot.tree.sync.await_count==1
        p.check_model=AsyncMock(side_effect=ProviderError('unavailable'))
        with pytest.raises(ProviderError): await bot.setup_hook()
        assert bot.tree.sync.await_count==1
        assert r.quota.counts(303)==(0,0)
    finally: await bot.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('tools,finish,expected_calls,ok',[(True,'stop',2,True),(False,'stop',1,False),(True,'length',1,False)])
async def test_interactive_json_repair_once_only_when_eligible(config_factory,tools,finish,expected_calls,ok):
    cfg=config_factory('onemin',onemin_interactive_enabled=True,local_tools_enabled=tools)
    requests=[]
    def handler(request):
        payload=json.loads(request.content); requests.append(payload)
        if len(requests)==1:
            return sse([delta({'content':'Not JSON'},finish),{'choices':[],'usage':{'prompt_tokens':3,'completion_tokens':4}}])
        assert 'tools' not in payload and payload['response_format']=={'type':'json_object'}
        return sse([delta({'content':'{"answer":4}'},'stop'),{'choices':[],'usage':{'prompt_tokens':7,'completion_tokens':2}}])
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    try:
        if ok:
            ans=await p.complete_interactive('persona',[],'json',json_output=True)
            assert ans.text=='{"answer":4}' and ans.tokens_in==10 and ans.tokens_out==6
        else:
            with pytest.raises(ProviderError): await p.complete_interactive('persona',[],'json',json_output=True)
        assert len(requests)==expected_calls
    finally: await p.close()


def test_search_and_calculation_parity():
    for text in ('幫我上網查', '現在版本'):
        assert not web_requested('auto', text) and web_requested('on', text)
    assert calculate('2**100')==2**100
    with pytest.raises(ValueError): calculate('2**101')


@pytest.mark.asyncio
@pytest.mark.parametrize('advanced',[False,True])
async def test_all_provider_routes_use_same_normalization(config,monkeypatch,advanced):
    simulated_converter(monkeypatch)
    cfg=replace(output_config(config),cooldown_seconds=0)
    class Adapter:
        capabilities=Capabilities(web_search=advanced)
        complete=AsyncMock(return_value=Reply('频道里，软件!!!!'))
        complete_advanced=AsyncMock(return_value=Reply('频道里，软件!!!!',sources=('https://example.invalid/软件',),search_status='urls_present',search_entries=1))
        close=AsyncMock()
    p=Adapter();r=Runtime(cfg,p,quota=Quota(':memory:'))
    try:
        reply=await r.ask(guild_id=101,channel_id=202,user_id=303,private=True,question='hi',web='on' if advanced else 'off')
        assert reply.text=='頻道裡，軟體!!!!'
        if advanced:
            assert reply.sources==('https://example.invalid/软件',) and reply.search_entries==1
            p.complete.assert_not_awaited()
        else: p.complete_advanced.assert_not_awaited()
    finally: await r.close()
