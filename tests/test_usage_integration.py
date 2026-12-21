"""Actual adapter accounting integration; no network or secrets."""
import httpx
import pytest
from botmenagerie.providers import create_provider, ProviderError
from botmenagerie.runtime import Runtime, Quota

@pytest.mark.parametrize('provider', ['openai','onemin','azure','openrouter','deepseek','groq','ollama','lmstudio','openai_compatible','anthropic','gemini','vertex','bedrock'])
@pytest.mark.asyncio
async def test_provider_accounting(provider,config_factory):
    cfg=config_factory(provider,google_project='demo-project',google_location='us-central1',aws_region='us-east-1')
    calls=[]
    usage={'prompt_tokens':11,'completion_tokens':7,'total_tokens':18,'prompt_tokens_details':{'cached_tokens':3},'completion_tokens_details':{'reasoning_tokens':2}}
    if provider=='openrouter': usage['cost']=0.001
    data={'choices':[{'finish_reason':'stop','message':{'content':'ok'}}],'usage':usage}
    expected=(11,7,18)
    if provider=='anthropic':
        data={'content':[{'type':'text','text':'ok'}],'stop_reason':'end_turn','usage':{'input_tokens':11,'output_tokens':7,'cache_read_input_tokens':3}}
        expected=(11,7,None)
    elif provider in ('gemini','vertex'):
        data={'candidates':[{'content':{'parts':[{'text':'ok'}]},'finishReason':'STOP'}],'usageMetadata':{'promptTokenCount':11,'candidatesTokenCount':7,'totalTokenCount':18,'cachedContentTokenCount':3,'thoughtsTokenCount':2}}
    def handler(r):
        calls.append(1); return httpx.Response(200,json=data)
    class FakeBedrock:
        def converse(self,**kwargs):
            calls.append(1); return {'output':{'message':{'content':[{'text':'ok'}]}},'stopReason':'end_turn','usage':{'inputTokens':11,'outputTokens':7,'totalTokens':18,'cacheReadInputTokens':3}}
    p=create_provider(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)) if provider!='bedrock' else None,bedrock_client=FakeBedrock() if provider=='bedrock' else None,google_token_getter=lambda:'mock-token')
    r=Runtime(cfg,p,quota=Quota(':memory:'))
    try:
        await r.ask(guild_id=101,channel_id=202,user_id=303,private=True,question='hello')
        assert len(calls)==1
        report=r.usage_meter.report(1)
        assert report['questions']==report['calls']==1
        row=r.usage_meter.db.execute('SELECT input_tokens,output_tokens,total_tokens FROM meter_calls').fetchone()
        assert row==expected
        if provider=='openrouter': assert report['costs']==[('USD','usage.cost',1,.001)]
    finally: await r.close()

@pytest.mark.asyncio
async def test_actual_provider_failure(config_factory):
    cfg=config_factory('openai')
    def handler(r): return httpx.Response(429,json={'error':{'message':'private'},'usage':{'prompt_tokens':5}})
    p=create_provider(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    r=Runtime(cfg,p,quota=Quota(':memory:'))
    try:
        with pytest.raises(ProviderError): await r.ask(guild_id=101,channel_id=202,user_id=303,private=True,question='hello')
        assert r.usage_meter.db.execute('SELECT outcome,input_tokens,total_tokens FROM meter_calls').fetchone()==('error',5,None)
    finally: await r.close()

@pytest.mark.asyncio
async def test_tool_rounds_and_unified_json_meter(config_factory):
    from test_parity import sse,delta,call
    from botmenagerie.onemin import OneminAdapter
    cfg=config_factory('onemin',onemin_interactive_enabled=True,cooldown_seconds=0)
    seen=[]
    def handler(r):
        seen.append('text')
        data={'choices':[],'usage':{'prompt_tokens':10,'completion_tokens':5,'total_tokens':15}}
        if len(seen)==1: return sse([call('calculator','{"expression":"2+3"}'),data,data])
        return sse([delta({'content':'{"ok":true}'},'stop'),data])
    def extra(r):
        seen.append('unified'); return httpx.Response(200,json={'aiRecord':{'status':'SUCCESS','teamUser':{'usedCredit':500},'aiRecordDetail':{'resultObject':['not JSON'],'promptObject':{'searchContentList':[]}}}})
    p=OneminAdapter(cfg,client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),extra_client=httpx.AsyncClient(base_url='https://api.1min.ai/api/',transport=httpx.MockTransport(extra)))
    r=Runtime(cfg,p,quota=Quota(':memory:'))
    try:
        args=dict(guild_id=101,channel_id=202,user_id=303,private=True,question='calculate')
        await r.ask(**args)
        await r.ask(**dict(args,web='on',json_output=True))
        assert seen==['text','text','unified','text']
        rows=r.usage_meter.db.execute('SELECT request_id,feature,total_tokens,cost FROM meter_calls ORDER BY rowid').fetchall()
        assert rows[0][0]==rows[1][0] and rows[2][0]==rows[3][0] and rows[0][0]!=rows[2][0]
        assert rows[0][2]==rows[1][2]==rows[3][2]==15 and rows[2][2:] == (None,None)
        assert 'tool' in rows[0][1] and 'json_repair' in rows[3][1]
        assert r.usage_meter.report()['questions']==2
    finally: await r.close()

@pytest.mark.asyncio
async def test_owner_only_report(config,monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace as NS
    from unittest.mock import AsyncMock
    from test_parity import fake_discord,FakeProvider,Message
    from botmenagerie.discord_bot import build_client
    fake_discord(monkeypatch)
    cfg=replace(config,allow_members=True); r=Runtime(cfg,FakeProvider(),quota=Quota(':memory:'))
    client=build_client(cfg,r)
    try:
        for uid,days,export,detailed in [(707,1,True,True),(303,2,True,True),(303,True,True,False),(303,1.0,False,False),(303,1,False,False),(303,7,True,True),(303,30,True,False)]:
            msg=Message(uid=uid)
            i=NS(guild=msg.guild,guild_id=101,channel_id=202,user=msg.author,response=NS(send_message=AsyncMock(),defer=AsyncMock()),edit_original_response=AsyncMock())
            await client.tree.group.commands['usage_stats'](i,days=days,export=export,detailed=detailed)
            if uid==707 or days==2 or type(days) is not int:
                i.response.send_message.assert_awaited_once(); i.edit_original_response.assert_not_awaited()
                assert i.response.send_message.await_args.kwargs['ephemeral'] is True
            else:
                assert i.response.defer.await_args.kwargs['ephemeral'] is True
                kw=i.edit_original_response.await_args.kwargs
                assert 'API usage report' in kw['content'] and '?' not in kw['content']
                assert ('Detailed statistics' in kw['content']) == detailed
                assert any(f.filename=='usage-daily.csv' for f in kw['attachments']) == export
    finally: await r.close()
