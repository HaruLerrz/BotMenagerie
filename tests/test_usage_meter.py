"""Credential-free shared ledger regression, runnable via unittest or pytest."""
import asyncio
import csv
import io
import json
import sqlite3
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import httpx
try:
    from botmenagerie.usage_meter import (Ledger, Call, MeteredClient, attach_meter, begin_request,
        end_request, extract_usage, request_tags, json_repair, CONTEXT, format_report, settings)
except ModuleNotFoundError:
    from usage_meter import (Ledger, Call, MeteredClient, attach_meter, begin_request,
        end_request, extract_usage, request_tags, json_repair, CONTEXT, format_report, settings)

NOW=datetime(2026,12,15,2,0,tzinfo=timezone.utc)

def add(l, values, *, provider='onemin', model='demo', feature='text', outcome='ok', at=None, ident=None, cost=None):
    ident=ident or uuid.uuid4().hex
    l.record(call_id=ident,request_id=uuid.uuid4().hex,at=at or l.clock(),provider=provider,model=model,
             feature=feature,outcome=outcome,finish='stop',values=values,cost=cost,
             unit='USD' if cost is not None else '',source='usage.cost' if cost is not None else '')
    return ident

class LedgerTests(unittest.TestCase):
    def test_documented_fields_and_unknown(self):
        u={'prompt_tokens':1615,'completion_tokens':57,'total_tokens':1672,
           'prompt_tokens_details':{'cached_tokens':100},'completion_tokens_details':{'reasoning_tokens':8}}
        self.assertEqual(extract_usage('onemin',{'usage':u})[0],(1615,57,1672,100,8))
        self.assertEqual(extract_usage('onemin',{'aiRecord':{'teamUser':{'usedCredit':12345},'aiRecordDetail':{'resultObject':['answer']}}},'unified'),((None,)*5,None,'',''))
        self.assertEqual(extract_usage('gemini',{'usageMetadata':{'promptTokenCount':9,'candidatesTokenCount':3,'totalTokenCount':19,'thoughtsTokenCount':7,'cachedContentTokenCount':2}})[0],(9,3,19,2,7))
        self.assertEqual(extract_usage('anthropic',{'usage':{'input_tokens':1,'output_tokens':3,'cache_read_input_tokens':50}})[0],(1,3,None,50,None))
        self.assertEqual(extract_usage('bedrock',{'usage':{'inputTokens':4,'outputTokens':5,'totalTokens':9,'cacheReadInputTokens':2}})[0],(4,5,9,2,None))
        self.assertEqual(extract_usage('openrouter',{'usage':{'cost':.00012}})[1:],(.00012,'USD','usage.cost'))
        self.assertEqual(extract_usage('openai',{'usage':{'prompt_tokens':True,'completion_tokens':-1,'total_tokens':1.2,'cost':999}}),((None,)*5,None,'',''))

    def test_migration_dedup_persist_and_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'usage.sqlite3'; db=sqlite3.connect(p)
            db.execute('CREATE TABLE usage(day TEXT,uid TEXT,n INTEGER,PRIMARY KEY(day,uid))')
            db.execute('INSERT INTO usage VALUES(?,?,?)',('2026-12-15','synthetic-user-id',7)); db.commit();db.close()
            l=Ledger(p,clock=lambda:NOW); l.question('onemin','demo'); a=add(l,(1615,57,1672,None,None)); add(l,(1615,57,1672,None,None),ident=a)
            add(l,(1617,1324,2941,None,None)); add(l,(None,)*5,feature='unified+search'); add(l,(None,)*5,feature='models');
            add(l,(10,2,12,2,1),provider='openrouter',model='vendor/model',cost=.0002); l.close()
            l=Ledger(p,clock=lambda:NOW); r=l.report(7,True)
            self.assertEqual(l.db.execute('SELECT n FROM usage').fetchone()[0],7)
            self.assertEqual((r['questions'],r['calls'],r['complete'],r['generation_calls']),(1,5,3,4))
            self.assertEqual(r['metrics']['total_tokens']['sum'],4625)
            self.assertEqual(r['metrics']['total_tokens']['median'],1672)
            self.assertEqual(r['metrics']['total_tokens']['p95'],2941)
            self.assertEqual(r['costs'],[('USD','usage.cost',1,.0002)])
            rows=list(csv.DictReader(io.StringIO(r['csv'].decode('utf-8-sig'))))
            self.assertTrue(all(None not in row for row in rows)); self.assertFalse(any(x in r['csv'] for x in (b'synthetic-user-id',a.encode(),b'request_id')))
            unknown=next(x for x in rows if x['feature']=='search+unified'); self.assertEqual(unknown['total_tokens_sum'],'')
            self.assertIn('UTC',format_report(r,zh=True)); l.close()

    def test_retention_and_cap_no_double_count(self):
        with tempfile.TemporaryDirectory() as d:
            clock=[NOW]; l=Ledger(Path(d)/'db',detail_days=2,daily_days=4,max_rows=100,clock=lambda:clock[0]);
            for _ in range(160): add(l,(1,2,3,None,None))
            r=l.report(1);self.assertEqual(r['calls'],160);self.assertLessEqual(r['retained'],100);self.assertIsNone(r['metrics']['total_tokens']['median']);self.assertEqual(r['metrics']['total_tokens']['sum'],480)
            clock[0]+=timedelta(days=2);l.cleanup(); l.cleanup();r=l.report(7)
            self.assertEqual((r['retained'],r['calls']),(0,160)); self.assertEqual(r['metrics']['total_tokens']['max'],3)
            l.close();l=Ledger(Path(d)/'db',detail_days=2,daily_days=4,max_rows=100,clock=lambda:clock[0]);l.cleanup();self.assertEqual(l.report(7)['calls'],160)
            clock[0]+=timedelta(days=2);l.cleanup();self.assertEqual(l.report(7)['calls'],0);l.close()

    def test_fail_open_locked_and_unknown_schema(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db';l=Ledger(p,clock=lambda:NOW)
            other=sqlite3.connect(p,isolation_level=None);other.execute('BEGIN IMMEDIATE')
            add(l,(1,2,3,None,None));self.assertGreater(l.failures,0);other.execute('ROLLBACK');other.close()
            add(l,(1,2,3,None,None));self.assertEqual(l.report()['calls'],1)
            l.db.execute("UPDATE meter_meta SET value='99' WHERE key='schema'");l.close();l=Ledger(p,clock=lambda:NOW);self.assertIsNone(l.db);l.close()

    def test_settings_and_safe_metadata(self):
        self.assertEqual(settings({}),(30,365,100000))
        for e in ({'USAGE_DETAIL_DAYS':'0'},{'USAGE_DETAIL_DAYS':'30','USAGE_DAILY_DAYS':'5'},{'USAGE_MAX_DETAIL_ROWS':'999999'}):
            with self.assertRaises(ValueError):settings(e)
        l=Ledger(':memory:',clock=lambda:NOW)
        add(l,(1,2,3,None,None),model='=formula',feature='text+https://private.invalid/secret',provider='unknown')
        row=l.db.execute('SELECT provider,model,feature FROM meter_calls').fetchone();self.assertEqual(row,('other','redacted-model','text'))
        self.assertNotIn(b'private.invalid',l.report(1,True)['csv']);l.close()

class HTTPTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_request_multiple_calls_and_unknown(self):
        l=Ledger(':memory:',clock=lambda:NOW);events=[]
        def handler(r):
            events.append(r.url.path)
            if r.url.path.endswith('assets'):return httpx.Response(200,json={'key':'private-asset'})
            if r.url.path.endswith('chat-with-ai'):return httpx.Response(200,json={'aiRecord':{'status':'SUCCESS','teamUser':{'usedCredit':999},'aiRecordDetail':{'resultObject':['private body']}}})
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':'private reply'}}],'usage':{'prompt_tokens':4,'completion_tokens':5,'total_tokens':9}})
        c=MeteredClient(httpx.AsyncClient(base_url='https://example.invalid/api/',transport=httpx.MockTransport(handler)),l,'onemin','demo')
        tok=begin_request(l,'onemin','demo',request_tags(json_output=True,remote_names=['private.png']))
        try:
            await c.post('assets',files={'asset':('private.png',b'secret bytes')})
            await c.post('chat-with-ai',json={'promptObject':{'prompt':'private prompt','settings':{'webSearchSettings':{'webSearch':True}}},'attachments':{'images':['private-asset']}})
            @json_repair
            async def format_again():return await c.post('https://example.invalid/chat/completions',json={'messages':[{'role':'user','content':'secret'}]})
            await format_again()
        finally:end_request(tok);await c.aclose()
        r=l.report(1,True);self.assertEqual((r['questions'],r['calls'],r['complete']),(1,3,1));self.assertEqual(len(events),3)
        self.assertEqual(l.db.execute('SELECT COUNT(DISTINCT request_id) FROM meter_calls').fetchone()[0],1)
        self.assertEqual(l.db.execute('SELECT feature FROM meter_calls ORDER BY rowid').fetchall(),[('image+upload',),('image+json+search+unified',),('json+json_repair+text',)])
        self.assertNotIn(b'private',r['csv']);self.assertIsNone(CONTEXT.get());l.close()

    async def test_stream_final_snapshot_once_and_incomplete(self):
        l=Ledger(':memory:',clock=lambda:NOW); n=[0]
        usage={'prompt_tokens':10,'completion_tokens':7,'total_tokens':17,'completion_tokens_details':{'reasoning_tokens':3}}
        def handler(r):
            n[0]+=1
            events=[{'choices':[{'delta':{'tool_calls':[{'index':0}]},'finish_reason':'tool_calls'}]}, {'choices':[],'usage':usage},{'choices':[],'usage':usage},{'choices':[],'usage':None}]
            raw=''.join('data: '+json.dumps(e)+'\n\n' for e in events)
            return httpx.Response(200,content=(raw+('data: [DONE]\n\n' if n[0]==1 else '')).encode())
        c=MeteredClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)),l,'onemin','demo')
        tok=begin_request(l,'onemin','demo')
        try:
            for _ in range(2):
                async with c.stream('POST','https://example.invalid/chat/completions',json={'messages':[]}) as r:
                    async for _line in r.aiter_lines():pass
        finally:end_request(tok);await c.aclose()
        self.assertEqual(l.db.execute('SELECT outcome,total_tokens,reasoning_tokens FROM meter_calls ORDER BY rowid').fetchall(),[('ok',17,3),('incomplete',17,3)])
        r=l.report(); self.assertEqual((r['questions'],r['calls'],r['failed'],r['metrics']['total_tokens']['sum']),(1,2,1,34)); l.close()

    async def test_failure_reported_usage_and_db_failure_does_not_break_answer(self):
        l=Ledger(':memory:',clock=lambda:NOW); n=[0]
        def handler(r):
            n[0]+=1
            if n[0]==1:return httpx.Response(429,json={'error':'secret','usage':{'total_tokens':5}})
            if n[0]==2:raise httpx.ConnectError('secret network')
            return httpx.Response(200,json={'choices':[{'message':{'content':'ok'}}],'usage':{'total_tokens':3}})
        c=MeteredClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)),l,'openai','demo')
        try:
            self.assertEqual((await c.post('https://example.invalid/v1/chat/completions')).status_code,429)
            with self.assertRaises(httpx.ConnectError):await c.post('https://example.invalid/v1/chat/completions')
            self.assertEqual(l.db.execute('SELECT outcome,total_tokens FROM meter_calls ORDER BY rowid').fetchall(),[('error',5),('error',None)])
            with patch.object(l,'record',side_effect=sqlite3.OperationalError('secret')):
                self.assertEqual((await c.post('https://example.invalid/v1/chat/completions')).json()['choices'][0]['message']['content'],'ok')
            self.assertGreater(l.failures,0); self.assertEqual(n[0],3)
        finally:await c.aclose();l.close()

    async def test_concurrent_requests_isolated(self):
        l=Ledger(':memory:',clock=lambda:NOW)
        async def handler(r):await asyncio.sleep(0);return httpx.Response(200,json={'usage':{'total_tokens':1}})
        c=MeteredClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)),l,'openai','demo')
        async def run():
            token=begin_request(l,'openai','demo')
            try:
                for _ in range(2): await c.post('https://example.invalid/chat/completions')
            finally:end_request(token)
        try: await asyncio.gather(run(),run());self.assertEqual(l.db.execute('SELECT COUNT(*) FROM meter_calls GROUP BY request_id ORDER BY COUNT(*)').fetchall(),[(2,),(2,)])
        finally: await c.aclose();l.close()

if __name__=='__main__':unittest.main()
