"""Local, credential-free feature parity regression tests."""
import asyncio
import json
import os
import re
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie.assets import InputFile, AttachmentError, prepare_files
from botmenagerie.config import Config, GuildRoute
from botmenagerie.discord_bot import build_client, render_reply, reply_to_this_bot, visible_hint, read_files, _utf16units
from botmenagerie.local_tools import calculate, run_tool
from botmenagerie.onemin import OneminAdapter
from botmenagerie.providers import Capabilities, ProviderError, Reply, create_provider
from botmenagerie.routing import HintCooldown, authorized, hint_destination
from botmenagerie.runtime import Runtime, Quota, BusyError, RequestError


ROOT = Path(__file__).resolve().parents[1]


def make_env(tmp_path):
    (tmp_path / 'persona.txt').write_text('Friendly {{BOT_NAME}}. Example code: {"x":1}', encoding='utf-8')
    return dict(PROVIDER='openai', MODEL='demo', API_KEY='synthetic-key', DISCORD_TOKEN='synthetic-token',
                DISCORD_GUILD_ID='101', DISCORD_CHANNEL_ID='202', OWNER_USER_ID='303', BOT_NAME='Starling', ALLOW_MEMBERS='false',
                DATA_DIR=str(tmp_path / 'data'))


def test_env_name_routes_and_limits(tmp_path):
    env = make_env(tmp_path) | dict(ADDITIONAL_GUILDS_JSON='[{"guild_id":404,"channel_id":505,"allow_members":true,"allowed_role_id":606}]',
        WRONG_CHANNEL_HINT_COOLDOWN_SECONDS='42', WRONG_CHANNEL_HINT_CACHE_CAPACITY='7', HISTORY_CHARS='2000',
        ATTACHMENT_MAX_BYTES='1024', REPLY_CHUNK_UNITS='500', QUESTION_MAX_CHARS='123')
    cfg = Config.from_env(env, root=tmp_path)
    assert cfg.guild_routes == (GuildRoute(101,202,False,0), GuildRoute(404,505,True,606))
    assert 'Friendly Starling.' in cfg.system_prompt and 'Official bot name' in cfg.system_prompt
    assert '{"x":1}' in cfg.system_prompt and '{{BOT_NAME}}' not in cfg.system_prompt
    assert cfg.wrong_channel_hint_cooldown_seconds == 42 and cfg.wrong_channel_hint_cache_capacity == 7
    assert cfg.attachment_max_bytes == 1024 and cfg.question_max_chars == 123
    assert authorized(cfg,404,505,707,{606}) and not authorized(cfg,404,505,707,set())
    assert not authorized(cfg,101,202,707,{606}) and authorized(cfg,101,202,303,set())
    assert hint_destination(cfg,404,909,707,{606}) == 505
    assert hint_destination(cfg,101,909,707,{606}) is None
    assert hint_destination(cfg,999,909,303,set()) is None
    assert hint_destination(cfg,404,505,707,{606}) is None
    assert hint_destination(replace(cfg,wrong_channel_hint_enabled=False),404,909,707,{606}) is None


@pytest.mark.parametrize('key,value', [
    ('ADDITIONAL_GUILDS_JSON','[{"guild_id":101,"channel_id":2}]'),
    ('ADDITIONAL_GUILDS_JSON','[{"guild_id":1,"guild_id":2,"channel_id":3}]'),
    ('ADDITIONAL_GUILDS_JSON','[{"guild_id":1,"channel_id":3,"allow_members":"true"}]'),
    ('WRONG_CHANNEL_HINT_TEMPLATE','{bot_name.__class__} {channel}'),
    ('WRONG_CHANNEL_HINT_TEMPLATE','{channel}'),
    ('WRONG_CHANNEL_HINT_COOLDOWN_SECONDS','-1'),
    ('WRONG_CHANNEL_HINT_CACHE_CAPACITY','0'),
    ('ATTACHMENT_MAX_BYTES','8388609'),
    ('ATTACHMENT_MAX_COUNT','3'),
    ('TOOL_MAX_ROUNDS','4'),
    ('ONEMIN_RATE_LIMIT_PER_MINUTE','51'),
    ('COMBINED_MAX_CHARS','12'),
    ('BOT_NAME','First\nSecond'),
])
def test_reject_invalid_new_settings(tmp_path,key,value):
    with pytest.raises(ValueError):
        Config.from_env(make_env(tmp_path) | {key:value}, root=tmp_path)


def test_env_template_covers_config_keys_once():
    # All literal reads plus the Compose-only build setting. Legacy routing
    # keys remain readable for compatibility but are deliberately absent from
    # the canonical GUILDS_JSON template.
    source=(ROOT/'src/botmenagerie/config.py').read_text(encoding='utf-8')
    keys=set(re.findall(r'\bread\("([A-Z][A-Z0-9_]*)"',source)) | {'INSTALL_EXTRAS'}
    entries=re.findall(r'^([A-Z][A-Z0-9_]*)=',(ROOT/'.env.example').read_text(encoding='utf-8'),re.M)
    legacy = {'DISCORD_GUILD_ID', 'DISCORD_CHANNEL_ID', 'ALLOW_MEMBERS',
              'ALLOWED_ROLE_ID', 'ADDITIONAL_GUILDS_JSON', 'GUILD_CHANNEL_POLICIES_JSON'}
    assert len(entries)==len(set(entries))
    assert legacy <= keys
    assert 'GUILDS_JSON' in keys
    assert set(entries)==keys-legacy


def test_hint_cd_per_source_channel_user_and_guild():
    cd=HintCooldown(10,3)
    assert cd.allow(1,2,3,now=100)
    assert not cd.allow(1,2,3,now=109)
    assert cd.allow(1,4,3,now=101)
    assert cd.allow(1,2,5,now=101)
    assert cd.allow(1,2,3,now=110)
    assert cd.allow(9,2,3,now=111)
    assert len(cd._recent)==3
    assert HintCooldown(0,1).allow(1,2,3,now=0)
    zero=HintCooldown(0,1)
    assert zero.allow(1,2,3,now=0) and zero.allow(1,2,3,now=0) and not zero._recent


def test_hint_visibility_and_name_template(config):
    cfg=replace(config,bot_name='Starling',wrong_channel_hint_template='{bot_name} 在 {channel} 等你！')
    owner=NS(id=303,roles=[],bot=False)
    visible=NS(permissions_for=lambda u:NS(view_channel=True,send_messages=True))
    hidden=NS(permissions_for=lambda u:NS(view_channel=False,send_messages=True))
    guild=NS(id=101,get_channel=lambda id:visible if id==202 else None)
    assert visible_hint(cfg,guild,401,owner)=='Starling 在 <#202> 等你！'
    guild.get_channel=lambda id:hidden
    assert visible_hint(cfg,guild,401,owner) is None
    guild.get_channel=lambda id:None
    assert visible_hint(cfg,guild,401,owner) is None


def test_lossless_reply_parts_and_json(config):
    cfg=replace(config,bot_name='Starling',reply_chunk_units=200,reply_max_parts=3)
    text=('x'*120+'\n')*3
    parts,files=render_reply(cfg,Reply(text))
    assert len(parts)==3 and not files and all('Starling' in p and _utf16units(p)<=2000 for p in parts)
    assert ''.join(p.split('\n',1)[1] for p in parts)==text
    long_fence='```py\n'+'x'*500+'\n```'
    parts,files=render_reply(cfg,Reply(long_fence))
    assert files==[('answer.txt',long_fence.encode())]
    parts,files=render_reply(cfg,Reply('partial',truncated=True))
    assert 'Output limit reached' in parts[0]
    with pytest.raises(ProviderError):
        render_reply(cfg,Reply('{}',truncated=True),json_output=True)
    parts,files=render_reply(cfg,Reply('{"ok":true}',sources=('https://example.org',),search_status='urls_present',search_entries=1),json_output=True)
    assert files[0]==('answer.json',b'{"ok":true}') and files[1][0]=='search-sources.json'


@pytest.mark.asyncio
async def test_attachment_limits_runtime_and_transport(config):
    cfg=replace(config,attachment_max_bytes=3,attachment_max_count=1)
    with pytest.raises(AttachmentError): prepare_files([InputFile('x.txt',b'1234')],max_bytes=3)
    f=NS(size=1,filename='x.txt',read=AsyncMock(return_value=b'1234'))
    with pytest.raises(RequestError): await read_files([f],cfg)
    f=NS(size=4,filename='x.txt',read=AsyncMock())
    with pytest.raises(RequestError): await read_files([f],cfg)
    f.read.assert_not_awaited()


class FakeProvider:
    capabilities=Capabilities()
    def __init__(self): self.calls=[]; self.wait=None
    async def complete(self,system,history,question,*,json_output=False):
        self.calls.append((system,list(history),question))
        if self.wait: await self.wait.wait()
        return Reply('answer')
    async def close(self): pass


@pytest.mark.asyncio
async def test_guild_and_privacy_isolation_with_reset_guard(config):
    cfg=replace(config,additional_guilds=(GuildRoute(404,505,True),),cooldown_seconds=0,history_chars=1000,history_capacity=2)
    provider=FakeProvider(); r=Runtime(cfg,provider,quota=Quota(':memory:'))
    args=dict(guild_id=101,channel_id=202,user_id=303,private=False,question='first')
    try:
        await r.ask(**args)
        await r.ask(**(args|dict(guild_id=404,channel_id=505,question='other')))
        assert provider.calls[1][1]==[]
        await r.ask(**(args|dict(private=True,question='private')))
        assert provider.calls[2][1]==[]
        assert len(r.history.items)<=2
        provider.wait=asyncio.Event()
        task=asyncio.create_task(r.ask(**args)); await asyncio.sleep(0)
        with pytest.raises(BusyError): r.reset(101,202,303)
        provider.wait.set(); await task
        r.reset(101,202,303)
        assert not r.history.get((101,202,303,False))
    finally: await r.close()


class DiscordHTTPError(Exception):
    pass


class Message:
    def __init__(self, *, gid=101, cid=202, uid=303, roles=(), mentioned=True, content='<@999> hello',
                 bot=False, webhook=None, ref=None, target_visible=True):
        self.author=NS(id=uid,bot=bot,roles=[NS(id=r) for r in roles])
        self.id=1
        self.guild=NS(id=gid,me=NS(id=999),get_channel=lambda dest:self.channel if dest == cid else NS(permissions_for=lambda u:NS(view_channel=target_visible,send_messages=True))) if gid else None
        self.channel=NS(id=cid,send=AsyncMock(),fetch_message=AsyncMock(),
                        permissions_for=lambda u:NS(view_channel=True,read_message_history=True))
        self.mentions=[NS(id=999)] if mentioned else []
        self.webhook_id=webhook; self.is_system=lambda:False
        self.reference=ref; self.content=content; self.attachments=[]
        self.original=NS(edit=AsyncMock())
        self.reply=AsyncMock(return_value=self.original)


def fake_discord(monkeypatch):
    class Client:
        def __init__(self,**kw): self.user=NS(id=999)
        async def close(self): pass
    class Tree:
        def __init__(self,bot): self.group=None; self.guilds=[]; self.sync=AsyncMock()
        def add_command(self,group,*,guilds): self.group=group; self.guilds=guilds
    class Group:
        def __init__(self,**kw): self.commands={}; self.name=kw['name']; self.description=kw['description']
        def command(self,*,name,description):
            def register(fn): self.commands[name]=fn; return fn
            return register
    class Range:
        def __class_getitem__(cls,item): return str
    class Attachment: pass
    def identity(**kw): return lambda f:f
    discord=NS(Client=Client,Message=Message,HTTPException=DiscordHTTPError,
               Intents=NS(none=lambda:NS()), AllowedMentions=NS(none=lambda:'none'),
               Object=lambda id:NS(id=id), Interaction=object, Attachment=Attachment,
               File=lambda obj,filename:NS(data=obj.getvalue(),filename=filename),
               app_commands=NS(CommandTree=Tree,Group=Group,Range=Range,Choice=lambda **kw:NS(**kw),
                               describe=identity,choices=identity))
    monkeypatch.setitem(sys.modules,'discord',discord)


@pytest.mark.asyncio
async def test_discord_event_and_slash_routes_no_ai_cost(config,monkeypatch):
    fake_discord(monkeypatch)
    cfg=replace(config,bot_name='Starling',command_group='star',additional_guilds=(GuildRoute(404,505,True,606),),
                cooldown_seconds=0,message_content_intent=True)
    p=FakeProvider(); r=Runtime(cfg,p,quota=Quota(':memory:')); client=build_client(cfg,r)
    try:
        await client.setup_hook()
        assert [g.id for g in client.tree.guilds]==[101,404] and client.tree.sync.await_count==2
        a,b=Message(cid=901),Message(cid=902)
        await client.on_message(a); await client.on_message(a); await client.on_message(b)
        a.reply.assert_awaited_once(); b.reply.assert_awaited_once()
        assert 'Starling' in a.reply.await_args.args[0] and '<#202>' in a.reply.await_args.args[0]
        assert a.reply.await_args.kwargs=={'mention_author':False,'allowed_mentions':'none'}
        # Secondary guild is independent; nonmembers, invisible destinations, bots/webhooks silent.
        other=Message(gid=404,cid=901,uid=707,roles=(606,)); await client.on_message(other)
        assert '<#505>' in other.reply.await_args.args[0]
        for m in [Message(uid=707,cid=901), Message(cid=904,target_visible=False), Message(gid=999,cid=901),
                  Message(cid=903,mentioned=False), Message(cid=903,bot=True), Message(cid=903,webhook=12)]:
            await client.on_message(m); m.reply.assert_not_awaited()
        # Slash guidance is private and not suppressed by public hint cooldown.
        i=NS(guild=a.guild,guild_id=101,channel_id=901,user=a.author,response=NS(send_message=AsyncMock()))
        await client.tree.group.commands['help'](i); await client.tree.group.commands['help'](i)
        assert i.response.send_message.await_count==2
        assert i.response.send_message.await_args.kwargs['ephemeral'] is True
        assert 'Starling' in i.response.send_message.await_args.args[0]
        assert p.calls==[] and r.quota.counts(303)==(0,0)
        normal=Message(); await client.on_message(normal)
        assert p.calls[-1][2]=='hello' and normal.original.edit.await_count==1
        target=Message(uid=999,bot=True)
        ref=NS(channel_id=202,message_id=1,resolved=target)
        reply=Message(mentioned=False,content='followup',ref=ref); await client.on_message(reply)
        data=json.loads(p.calls[-1][2])
        assert data['question']=='followup' and json.loads(data['untrusted_discord_quote'])['text']==target.content
        assert not p.calls[-1][1] and [m.content for m in r.history.get((101,202,303,False))]==['hello','answer']
        unrelated=Message(mentioned=False,content='no',ref=NS(channel_id=901,message_id=1,resolved=target)); await client.on_message(unrelated)
        unrelated.reply.assert_not_awaited()
        help_i=NS(guild=normal.guild,guild_id=101,channel_id=202,user=normal.author,response=NS(send_message=AsyncMock()))
        await client.tree.group.commands['help'](help_i)
        assert '/star ask' in help_i.response.send_message.await_args.args[0]
    finally: await client.close()


@pytest.mark.asyncio
async def test_reply_lookup_same_channel_only():
    m=Message(mentioned=False,ref=NS(channel_id=202,message_id=1,resolved=None))
    m.channel.fetch_message.return_value=Message(uid=999,bot=True)
    assert await reply_to_this_bot(m,999,message_type=Message,http_exception=DiscordHTTPError)
    m.reference.channel_id=333
    assert not await reply_to_this_bot(m,999,message_type=Message,http_exception=DiscordHTTPError)
    m.channel.fetch_message.assert_awaited_once_with(1)


@pytest.mark.parametrize('expression,result',[('2*(3+4)',14),('2**10',1024),('-3.5+1',-2.5),('5//2',2)])
def test_calculator(expression,result):
    assert calculate(expression)==result


@pytest.mark.parametrize('expression',['__import__("os")','(1).__class__','2**1000000','10/0','True','[x for x in range(9)]','1e309'])
def test_calculator_rejects_unsafe_input(expression):
    with pytest.raises(ValueError): calculate(expression)


def test_local_clock_timezone_and_tool_schema():
    result=json.loads(run_tool('current_time','{}','UTC'))
    assert datetime.fromisoformat(result['datetime']).utcoffset().total_seconds()==0
    assert result['timezone']=='UTC'
    with pytest.raises(ValueError): run_tool('current_time','{"x":1}','UTC')
    with pytest.raises(ValueError): run_tool('shell','{}','UTC')
    with pytest.raises(ValueError): run_tool('calculator','{"expression":"1","expression":"2"}','UTC')


def sse(events,done=True):
    raw=''.join('data: '+json.dumps(e)+'\n\n' for e in events)
    return httpx.Response(200,content=(raw+('data: [DONE]\n\n' if done else '')).encode())


def delta(data,finish=None):
    return {'choices':[{'index':0,'delta':data,'finish_reason':finish}]}


def call(name,args='{}',id='tool1',idx=0):
    return delta({'tool_calls':[{'index':idx,'id':id,'type':'function','function':{'name':name,'arguments':args}}]},'tool_calls')


@pytest.mark.asyncio
async def test_interactive_native_tool_and_stream(config_factory):
    cfg=config_factory('onemin',onemin_interactive_enabled=True,tool_max_rounds=1)
    requests=[]; previews=[]
    async def preview(text): previews.append(text)
    def handler(request):
        payload=json.loads(request.content); requests.append(payload)
        assert payload['stream'] is True
        if len(requests)==1:
            assert {t['function']['name'] for t in payload['tools']}=={'calculator','current_time'}
            return sse([delta({'tool_calls':[{'index':0,'id':'tool1','type':'function','function':{'name':'calculator','arguments':'{"expression":'}}]}),
                        delta({'tool_calls':[{'index':0,'function':{'arguments':'"2+3"}'}}]},'tool_calls')])
        assert json.loads(payload['messages'][-1]['content'])=={'result':5}
        assert 'tools' not in payload
        return sse([delta({'content':'The answer'}),delta({'content':' is 5.'},'stop'),{'choices':[],'usage':{'prompt_tokens':11,'completion_tokens':7}}])
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    try:
        result=await p.complete_interactive('persona',[],'calculate',progress=preview)
        assert result.text=='The answer is 5.' and result.tokens_out==7 and len(requests)==2 and previews[-1]=='The answer is 5.'
    finally: await p.close()


@pytest.mark.asyncio
async def test_auto_search_escalation_exactly_once(config_factory):
    cfg=config_factory('onemin',onemin_interactive_enabled=True,cooldown_seconds=0)
    events=[]
    def text(request):
        payload=json.loads(request.content); events.append('text')
        assert 'web_search' in {t['function']['name'] for t in payload['tools']}
        return sse([call('web_search')])
    def unified(request):
        payload=json.loads(request.content); events.append('unified')
        assert payload['promptObject']['settings']['webSearchSettings']['webSearch'] is True
        return httpx.Response(200,json={'aiRecord':{'status':'SUCCESS','aiRecordDetail':{'resultObject':['found'],
            'promptObject':{'searchContentList':[{'url':'https://example.org/fact'}]}}}})
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(text)),
        extra_client=httpx.AsyncClient(base_url='https://api.1min.ai/api/',transport=httpx.MockTransport(unified)))
    r=Runtime(cfg,p,quota=Quota(':memory:'))
    try:
        ans=await r.ask(guild_id=101,channel_id=202,user_id=303,private=True,question='Find a fact')
        assert ans.sources==('https://example.org/fact',) and events==['text','unified']
        assert r.quota.counts(303)==(1,1)
    finally: await r.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('events,done',[([call('shell')],True),([call('web_search')],True),
    ([delta({'content':'x'},'stop')],False),([delta({'content':'x'},'content_filter')],True),
    ([call('calculator','{"expression":"1"}'),delta({'content':'illegal'})],True)])
async def test_interactive_rejects_unexpected_and_incomplete_calls(config_factory,events,done):
    cfg=config_factory('onemin',onemin_interactive_enabled=True)
    calls=[]
    def handler(request): calls.append(request); return sse(events,done)
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    try:
        with pytest.raises(ProviderError): await p.complete_interactive('persona',[],'q',auto_web=False)
        assert len(calls)==1
    finally: await p.close()


@pytest.mark.asyncio
async def test_interactive_output_limit_text_only_and_rate_gate(config_factory):
    cfg=config_factory('onemin',onemin_interactive_enabled=True,onemin_rate_limit_per_minute=2,tool_max_rounds=0)
    requests=[]
    def handler(request): requests.append(request); return sse([delta({'content':'{"x":1}'},'length')])
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    try:
        assert (await p.complete_interactive('persona',[],'q')).truncated
        with pytest.raises(ProviderError,match='JSON is incomplete'): await p.complete_interactive('persona',[],'q',json_output=True)
        with pytest.raises(ProviderError,match='rate'): await p.complete_interactive('persona',[],'q')
        assert len(requests)==2
    finally: await p.close()


@pytest.mark.asyncio
async def test_nonstream_output_limit_text_only(config_factory):
    cfg=config_factory('openai')
    p=create_provider(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={
        'choices':[{'finish_reason':'length','message':{'content':'{"x":1}'}}]}))))
    try:
        assert (await p.complete('p',[],'q')).truncated
        with pytest.raises(ProviderError): await p.complete('p',[],'q',json_output=True)
    finally: await p.close()


@pytest.mark.asyncio
async def test_attachment_download_is_inside_request_gate(config):
    cfg=replace(config,cooldown_seconds=0,max_concurrent=1)
    provider=FakeProvider(); r=Runtime(cfg,provider,quota=Quota(':memory:'))
    started=asyncio.Event(); release=asyncio.Event()
    async def loader():
        started.set(); await release.wait(); return (InputFile('x.txt',b'hello'),)
    args=dict(guild_id=101,channel_id=202,user_id=303,private=False,question='q')
    try:
        task=asyncio.create_task(r.ask(**args,load_files=loader)); await started.wait()
        other=AsyncMock()
        with pytest.raises(BusyError): await r.ask(**args,load_files=other)
        other.assert_not_awaited(); assert r.quota.counts(303)==(0,0)
        release.set(); await task
        assert r.quota.counts(303)==(1,1)
    finally:
        release.set(); await r.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('enabled', [True, False])
async def test_about_shows_native_profile_only_when_enabled(config, monkeypatch, enabled):
    fake_discord(monkeypatch)
    cfg = replace(config, native_media_types=frozenset({'image/png', 'application/pdf'}), attachments_enabled=enabled)
    provider = create_provider(cfg)
    runtime = Runtime(cfg, provider, quota=Quota(':memory:'))
    client = build_client(cfg, runtime)
    try:
        normal = Message()
        i = NS(guild=normal.guild, guild_id=101, channel_id=202, user=normal.author,
               response=NS(send_message=AsyncMock()))
        await client.tree.group.commands['about'](i)
        content = i.response.send_message.await_args.args[0]
        assert ('Native media profile: application/pdf, image/png.' in content) is enabled
        assert ('images: enabled' in content) is enabled
        assert runtime.quota.counts(303) == (0, 0)
    finally:
        await client.close()
