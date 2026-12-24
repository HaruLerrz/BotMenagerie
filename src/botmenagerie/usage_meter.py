"""Local API accounting. Only bounded scalar metadata crosses the storage boundary.

No prompt, URL, user ID, provider request ID, or response body is retained.
Token fields are provider-reported, not inferred. SQLite is additive to the quota DB.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import os
import re
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone, timedelta
from functools import wraps
from pathlib import Path

import httpx

log = logging.getLogger(__name__)
METRICS = ('input_tokens', 'output_tokens', 'total_tokens', 'cached_tokens', 'reasoning_tokens')
TAGS = frozenset(('text', 'search', 'image', 'document', 'local_attachment', 'youtube', 'json', 'tool',
                  'json_repair', 'upload', 'models', 'unified', 'other', 'video_metadata'))
PROVIDERS = frozenset(('onemin', 'openai', 'azure', 'anthropic', 'gemini', 'vertex', 'bedrock', 'openrouter',
                       'deepseek', 'groq', 'ollama', 'lmstudio', 'openai_compatible', 'youtube'))
FINISHES = frozenset(('stop', 'length', 'tool_calls', 'content_filter', 'end_turn', 'stop_sequence', 'max_tokens',
                      'STOP', 'MAX_TOKENS', 'SAFETY', 'RECITATION', 'guardrail_intervened', 'tool_use', 'error'))
CONTEXT = ContextVar('meter_request', default=None)
STAGE = ContextVar('meter_stage', default=None)
MAX_VALUE = 10**12
MAX_CSV_BYTES = 6 * 1024 * 1024
MAX_DAILY_ROWS = 100_000


def _dict(value):
    return value if isinstance(value, dict) else {}


def _num(value):
    return value if type(value) is int and 0 <= value <= MAX_VALUE else None


def _amount(value):
    return float(value) if type(value) in (int, float) and 0 <= value <= MAX_VALUE and math.isfinite(value) else None


def _provider(value):
    return value if value in PROVIDERS else 'other'


def _model(value):
    # Only short model identifiers; never persist URLs, whitespace, query strings or secret-like values.
    if (isinstance(value, str) and len(value) <= 128 and
            (re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/@-]{0,127}', value) or
             re.fullmatch(r'@cf/[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*', value))
            and '://' not in value and not value.startswith(('sk-', 'sk_', 'AIza', 'AKIA', 'eyJ'))):
        return value
    return 'redacted-model'


def _csv_model(value):
    # CSV cells starting with @ may be interpreted as formulas by spreadsheet programs.
    # Keep the exact provider model in SQLite and Discord; export a literal-text prefix.
    return "'" + value if value.startswith('@') else value


def _feature(tags):
    return '+'.join(sorted(set(tags) & TAGS)) or 'text'


def _now():
    return datetime.now(timezone.utc)


def _env_int(env, key, default, low, high):
    try:
        value = int(env.get(key, default))
    except (ValueError, TypeError):
        raise ValueError(f'Invalid {key}') from None
    if not low <= value <= high:
        raise ValueError(f'Invalid {key}')
    return value


def settings(env=None):
    env = os.environ if env is None else env
    detail = _env_int(env, 'USAGE_DETAIL_DAYS', 30, 1, 90)
    daily = _env_int(env, 'USAGE_DAILY_DAYS', 365, detail, 730)
    cap = _env_int(env, 'USAGE_MAX_DETAIL_ROWS', 100_000, 100, 250_000)
    return detail, daily, cap


def extract_usage(provider, data, route='chat'):
    """Allowlisted documented response fields. Missing stays None, including total.

    Anthropic input_tokens excludes separately reported cached input in some modes;
    Gemini candidatesTokenCount may exclude thoughts. Never recompute totals.
    1min Unified teamUser.usedCredit is cumulative and is deliberately ignored.
    """
    d = _dict(data)
    u = _dict(d.get('usage'))
    if provider == 'onemin' and route == 'unified':
        # Unified docs do not specify token or per-call credit counters. Only accept
        # explicitly named standard usage objects, not arbitrary nested metadata.
        record = _dict(d.get('aiRecord'))
        detail = _dict(record.get('aiRecordDetail'))
        u = u or _dict(record.get('usage')) or _dict(detail.get('usage'))
    if provider in ('gemini', 'vertex'):
        u = _dict(d.get('usageMetadata'))
        vals = (u.get('promptTokenCount'), u.get('candidatesTokenCount'), u.get('totalTokenCount'),
                u.get('cachedContentTokenCount'), u.get('thoughtsTokenCount'))
    elif provider == 'bedrock':
        vals = (u.get('inputTokens'), u.get('outputTokens'), u.get('totalTokens'),
                u.get('cacheReadInputTokens'), None)
    elif provider == 'anthropic':
        vals = (u.get('input_tokens'), u.get('output_tokens'), u.get('total_tokens'),
                u.get('cache_read_input_tokens'), None)
    else:
        vals = (u.get('prompt_tokens', u.get('input_tokens')), u.get('completion_tokens', u.get('output_tokens')),
                u.get('total_tokens'), _dict(u.get('prompt_tokens_details')).get('cached_tokens'),
                _dict(u.get('completion_tokens_details')).get('reasoning_tokens'))
        if vals[3] is None:
            vals = (*vals[:3], u.get('prompt_cache_hit_tokens'), vals[4])
    cost, unit, source = None, '', ''
    if provider == 'openrouter':
        cost = _amount(u.get('cost'))
        if cost is not None:
            unit, source = 'USD', 'usage.cost'
    # No documented per-request 1min credits field in either current response contract.
    return tuple(_num(v) for v in vals), cost, unit, source


class Ledger:
    def __init__(self, path, *, detail_days=30, daily_days=365, max_rows=100_000, clock=_now):
        if not 1 <= detail_days <= daily_days <= 730 or not 100 <= max_rows <= 250_000:
            raise ValueError('Invalid usage retention or cap')
        self.path = str(path)
        self.detail_days, self.daily_days, self.max_rows = detail_days, daily_days, max_rows
        self.clock = clock
        self.failures = 0
        self.last_warning = -1e9
        self.cleanup_day = None
        self.db = None
        self._init()

    def _warn(self):
        self.failures += 1
        now = time.monotonic()
        if now - self.last_warning >= 60:
            self.last_warning = now
            log.warning('API accounting unavailable or write dropped; generation continues')

    def _init(self):
        db = None
        try:
            db = sqlite3.connect(self.path, timeout=.05, isolation_level=None)
            db.execute('PRAGMA busy_timeout=50')
            db.execute('PRAGMA cache_size=-2048')
            db.execute('PRAGMA temp_store=FILE')
            # Local persistent SQLite volumes: readers of bounded reports need not
            # block quota/generation writers. SQLite can fall back to DELETE mode.
            if self.path != ':memory:':
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('PRAGMA wal_autocheckpoint=256')
                db.execute('PRAGMA journal_size_limit=4194304')
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meter_meta'").fetchone():
                version=db.execute("SELECT value FROM meter_meta WHERE key='schema'").fetchone()
                if version is None or version[0]!='1': raise RuntimeError('Unsupported accounting schema')
            columns = ', '.join(f'{m} INTEGER' for m in METRICS)
            stats = ', '.join(f'{m}_n INTEGER NOT NULL, {m}_sum INTEGER NOT NULL, {m}_max INTEGER' for m in METRICS)
            db.executescript(f'''
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS meter_calls (
                id TEXT PRIMARY KEY, request_id TEXT NOT NULL, at_utc TEXT NOT NULL, day TEXT NOT NULL,
                provider TEXT NOT NULL, model TEXT NOT NULL, feature TEXT NOT NULL,
                outcome TEXT NOT NULL, finish TEXT, {columns},
                cost REAL, cost_unit TEXT NOT NULL, cost_source TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS meter_calls_day ON meter_calls(day);
            CREATE TABLE IF NOT EXISTS meter_daily (
                day TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, feature TEXT NOT NULL,
                outcome TEXT NOT NULL, cost_unit TEXT NOT NULL, cost_source TEXT NOT NULL,
                calls INTEGER NOT NULL, complete INTEGER NOT NULL, {stats},
                cost_n INTEGER NOT NULL, cost_sum REAL NOT NULL,
                PRIMARY KEY(day,provider,model,feature,outcome,cost_unit,cost_source));
            CREATE TABLE IF NOT EXISTS meter_questions (
                day TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, questions INTEGER NOT NULL,
                PRIMARY KEY(day,provider,model));
            CREATE TABLE IF NOT EXISTS meter_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            INSERT OR IGNORE INTO meter_meta VALUES('schema','1');
            INSERT INTO meter_meta VALUES('raw_count',(SELECT COUNT(*) FROM meter_calls))
                ON CONFLICT(key) DO UPDATE SET value=excluded.value;
            INSERT INTO meter_meta VALUES('daily_count',(SELECT COUNT(*) FROM meter_daily))
                ON CONFLICT(key) DO UPDATE SET value=excluded.value;
            INSERT INTO meter_meta VALUES('question_count',(SELECT COUNT(*) FROM meter_questions))
                ON CONFLICT(key) DO UPDATE SET value=excluded.value;
            COMMIT;
            ''')
            if db.execute("SELECT value FROM meter_meta WHERE key='schema'").fetchone()[0] != '1':
                raise RuntimeError('Unsupported accounting schema')
            self.db = db
            self.cleanup()
        except (sqlite3.Error, OSError, RuntimeError):
            if db is not None:
                db.close()
            self._warn()

    @contextmanager
    def _transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield self.db
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    @staticmethod
    def _counter(db, key):
        return int(db.execute('SELECT value FROM meter_meta WHERE key=?', (key,)).fetchone()[0])

    @staticmethod
    def _bump(db, key, delta):
        db.execute('UPDATE meter_meta SET value=CAST(value AS INTEGER)+? WHERE key=?', (delta, key))

    def cleanup(self):
        """At most one run per UTC day, persisted marker; each delete is a bounded transaction.

        The aggregate is committed with each raw insert. Raw cleanup cannot race
        a separate aggregation job. Freed pages are reused; no automatic VACUUM.
        """
        if self.db is None:
            return
        today = self.clock().date().isoformat()
        if self.cleanup_day == today:
            return
        self.cleanup_day = today
        try:
            with self._transaction() as db:
                row = db.execute("SELECT value FROM meter_meta WHERE key='last_cleanup'").fetchone()
                if row and row[0] == today:
                    return
                db.execute("INSERT INTO meter_meta VALUES('last_cleanup',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (today,))
            detail_cut = (self.clock().date() - timedelta(days=self.detail_days - 1)).isoformat()
            daily_cut = (self.clock().date() - timedelta(days=self.daily_days - 1)).isoformat()
            # Bound total work even if an administrator reduced retention drastically.
            for _ in range(51):
                with self._transaction() as db:
                    n = db.execute('DELETE FROM meter_calls WHERE rowid IN (SELECT rowid FROM meter_calls WHERE day<? ORDER BY day LIMIT 5000)', (detail_cut,)).rowcount
                    self._bump(db, 'raw_count', -n)
                if n < 5000:
                    break
            for _ in range(21):
                with self._transaction() as db:
                    n = db.execute('DELETE FROM meter_daily WHERE rowid IN (SELECT rowid FROM meter_daily WHERE day<? AND NOT EXISTS (SELECT 1 FROM meter_calls WHERE meter_calls.day=meter_daily.day) ORDER BY day LIMIT 5000)', (daily_cut,)).rowcount
                    self._bump(db, 'daily_count', -n)
                    q = db.execute('DELETE FROM meter_questions WHERE rowid IN (SELECT rowid FROM meter_questions WHERE day<? ORDER BY day LIMIT 5000)', (daily_cut,)).rowcount
                    self._bump(db,'question_count',-q)
                if n < 5000 and q < 5000:
                    break
        except (sqlite3.Error, OSError, ValueError):
            self._warn()

    def question(self, provider, model):
        if self.db is None:
            self._warn(); return
        self.cleanup()
        try:
            with self._transaction() as db:
                key=(self.clock().date().isoformat(), _provider(provider), _model(model))
                n=db.execute('UPDATE meter_questions SET questions=questions+1 WHERE day=? AND provider=? AND model=?',key).rowcount
                if not n:
                    if self._counter(db,'question_count')>=MAX_DAILY_ROWS: raise ValueError('Question accounting cap')
                    db.execute('INSERT INTO meter_questions VALUES(?,?,?,1)',key)
                    self._bump(db,'question_count',1)
        except (sqlite3.Error, OSError, ValueError, OverflowError):
            self._warn()

    def record(self, *, call_id, request_id, at, provider, model, feature, outcome, finish, values, cost=None, unit='', source=''):
        if self.db is None:
            self._warn(); return
        self.cleanup()
        try:
            provider, model = _provider(provider), _model(model)
            feature = _feature(feature.split('+'))
            outcome = outcome if outcome in ('ok','error','incomplete','cancelled') else 'error'
            finish = finish if isinstance(finish, str) and finish in FINISHES else None
            values = tuple(_num(v) for v in values)
            if len(values) != len(METRICS):
                raise ValueError('Invalid metric count')
            cost = _amount(cost) if (provider, unit, source) == ('openrouter','USD','usage.cost') else None
            if cost is None:
                unit, source = '', ''
            # IDs originate only from UUID4, never upstream or Discord.
            if not all(isinstance(x,str) and re.fullmatch('[0-9a-f]{32}',x) for x in (call_id,request_id)):
                raise ValueError('Invalid correlation ID')
            at = at.astimezone(timezone.utc)
            day = at.date().isoformat()
            key = (day,provider,model,feature,outcome,unit,source)
            with self._transaction() as db:
                n = db.execute('INSERT OR IGNORE INTO meter_calls VALUES('+','.join('?' for _ in range(17))+')',
                    (call_id,request_id,at.isoformat(timespec='milliseconds'),day,provider,model,feature,outcome,finish,*values,cost,unit,source)).rowcount
                if not n:
                    return
                stats = []
                cols = ['calls','complete']
                updates = ['calls=calls+1','complete=complete+excluded.complete']
                for name, val in zip(METRICS,values):
                    cols += [name+'_n',name+'_sum',name+'_max']
                    stats += [int(val is not None),val if val is not None else 0,val]
                    updates += [f'{name}_n={name}_n+excluded.{name}_n', f'{name}_sum={name}_sum+excluded.{name}_sum',
                                f'{name}_max=CASE WHEN {name}_max IS NULL THEN excluded.{name}_max WHEN excluded.{name}_max IS NULL THEN {name}_max ELSE MAX({name}_max,excluded.{name}_max) END']
                cols += ['cost_n','cost_sum']
                updates += ['cost_n=cost_n+excluded.cost_n','cost_sum=cost_sum+excluded.cost_sum']
                exists = db.execute('SELECT 1 FROM meter_daily WHERE day=? AND provider=? AND model=? AND feature=? AND outcome=? AND cost_unit=? AND cost_source=?',key).fetchone()
                if not exists and self._counter(db,'daily_count') >= MAX_DAILY_ROWS:
                    raise ValueError('Daily accounting cap')
                vals = (*key,1,int(all(x is not None for x in values[:3])),*stats,int(cost is not None),cost or 0.)
                db.execute('INSERT INTO meter_daily(day,provider,model,feature,outcome,cost_unit,cost_source,'+','.join(cols)+') VALUES('+','.join('?' for _ in vals)+') ON CONFLICT DO UPDATE SET '+','.join(updates), vals)
                if not exists:
                    self._bump(db,'daily_count',1)
                self._bump(db,'raw_count',1)
                count = self._counter(db,'raw_count')
                if count > self.max_rows:
                    # Every evicted detail has already been committed into its daily aggregate.
                    n = db.execute('DELETE FROM meter_calls WHERE rowid IN (SELECT rowid FROM meter_calls ORDER BY day,rowid LIMIT ?)', (min(count, max(count-self.max_rows, min(512, max(1,self.max_rows//10)))),)).rowcount
                    self._bump(db,'raw_count',-n)
        except (sqlite3.Error, OSError, ValueError, OverflowError, TypeError):
            self._warn()

    def _read(self):
        if self.db is None:
            raise RuntimeError('API accounting unavailable')
        if self.path == ':memory:':
            return self.db, False
        db = sqlite3.connect(Path(self.path).resolve().as_uri()+'?mode=ro', uri=True, timeout=.1)
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA cache_size=-2048')
        db.execute('PRAGMA temp_store=FILE')
        deadline = time.monotonic() + 4.0
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 2000)
        return db, True

    def report(self, days=1, export=False):
        if type(days) is not int or days not in (1, 7, 30):
            raise ValueError('Select 1, 7, or 30 UTC days')
        today = self.clock().date()
        start = (today - timedelta(days=days-1)).isoformat()
        end = today.isoformat()
        db, close = self._read()
        try:
            db.execute('BEGIN')
            filt = (start,end)
            cond = 'day BETWEEN ? AND ?'
            q = db.execute('SELECT COALESCE(SUM(questions),0) FROM meter_questions WHERE '+cond,filt).fetchone()[0]
            calls, complete, failed = db.execute("SELECT COALESCE(SUM(calls),0),COALESCE(SUM(complete),0),COALESCE(SUM(CASE WHEN outcome!='ok' THEN calls ELSE 0 END),0) FROM meter_daily WHERE "+cond,filt).fetchone()
            retained = db.execute('SELECT COUNT(*) FROM meter_calls WHERE '+cond,filt).fetchone()[0]
            gen,gen_complete = db.execute("SELECT COALESCE(SUM(calls),0),COALESCE(SUM(complete),0) FROM meter_daily WHERE "+cond+" AND feature NOT IN ('models','video_metadata') AND instr('+'||feature||'+','+upload+')=0",filt).fetchone()
            stats = {}
            for name in METRICS:
                known,total,maximum = db.execute(f'SELECT COALESCE(SUM({name}_n),0),SUM({name}_sum),MAX({name}_max) FROM meter_daily WHERE '+cond,filt).fetchone()
                stat = {'known':known,'sum':total if known else None,'average':total/known if known else None,'max':maximum,'median':None,'p90':None,'p95':None}
                # Compute exact ranks only if the known population remains present.
                if known and db.execute(f'SELECT COUNT({name}) FROM meter_calls WHERE '+cond,filt).fetchone()[0] == known:
                    def kth(k):
                        return db.execute(f'SELECT {name} FROM meter_calls WHERE '+cond+f' AND {name} IS NOT NULL ORDER BY {name} LIMIT 1 OFFSET ?',(*filt,k-1)).fetchone()[0]
                    stat.update(median=(kth((known+1)//2)+kth((known+2)//2))/2,
                                p90=kth(math.ceil(known*.9)),p95=kth(math.ceil(known*.95)))
                stats[name] = stat
            groups = db.execute('SELECT provider,model,feature,SUM(calls),SUM(complete),SUM(total_tokens_n),SUM(total_tokens_sum) FROM meter_daily WHERE '+cond+' GROUP BY provider,model,feature ORDER BY SUM(calls) DESC,provider,model,feature LIMIT 20',filt).fetchall()
            costs = db.execute("SELECT cost_unit,cost_source,SUM(cost_n),SUM(cost_sum) FROM meter_daily WHERE "+cond+" AND cost_unit!='' GROUP BY cost_unit,cost_source",filt).fetchall()
            result = {'start':start,'end':end,'questions':q,'calls':calls,'complete':complete,'generation_calls':gen,'generation_complete':gen_complete,'failed':failed,'retained':retained,'metrics':stats,'groups':groups,'costs':costs,'write_failures_this_process':self.failures}
            if export:
                output=io.StringIO(newline=''); writer=csv.writer(output)
                cols=['day','provider','model','feature','outcome','cost_unit','cost_source','calls','complete']
                for name in METRICS: cols += [name+'_n',name+'_sum',name+'_max']
                cols += ['cost_n','cost_sum']
                writer.writerow(['record_type',*cols,'questions'])
                for row in db.execute('SELECT '+','.join(cols)+' FROM meter_daily WHERE '+cond+' ORDER BY day,provider,model,feature,outcome,cost_unit,cost_source',filt):
                    row=list(row)
                    row[2]=_csv_model(row[2])
                    for i,name in enumerate(cols):
                        if name.endswith('_sum') and row[i-1]==0: row[i]=None
                    writer.writerow(['api_daily',*row,''])
                    if output.tell()>MAX_CSV_BYTES: raise ValueError('CSV too large; select a shorter period')
                for day,provider,model,n in db.execute('SELECT day,provider,model,questions FROM meter_questions WHERE '+cond+' ORDER BY day,provider,model',filt):
                    writer.writerow(['questions',day,provider,_csv_model(model),*(['']*(len(cols)-3)),n])
                    if output.tell()>MAX_CSV_BYTES: raise ValueError('CSV too large; select a shorter period')
                result['csv']=output.getvalue().encode('utf-8-sig')
            db.execute('COMMIT')
            return result
        except BaseException:
            if db.in_transaction: db.execute('ROLLBACK')
            raise
        finally:
            if close: db.close()

    async def report_async(self, days=1, export=False):
        self.cleanup()
        if self.path==':memory:': return self.report(days,export)
        return await asyncio.to_thread(self.report,days,export)

    def close(self):
        if self.db is not None:
            self.db.close(); self.db=None


def begin_request(ledger, provider, model, tags=()):
    if ledger is not None:
        try: ledger.question(provider,model)
        except Exception: ledger._warn()
    return CONTEXT.set((uuid.uuid4().hex, frozenset(tags)&TAGS))


def end_request(token):
    if token is not None:
        CONTEXT.reset(token)


def json_repair(fn):
    @wraps(fn)
    async def wrapped(*args,**kwargs):
        token=STAGE.set('json_repair')
        try: return await fn(*args,**kwargs)
        finally: STAGE.reset(token)
    return wrapped


class Call:
    def __init__(self, ledger, provider, model, tags, route):
        self.ledger, self.provider, self.model, self.route = ledger, provider, model, route
        ctx=CONTEXT.get()
        self.request_id=ctx[0] if ctx else uuid.uuid4().hex
        self.id=uuid.uuid4().hex
        self.at=ledger.clock() if ledger is not None else _now()
        self.tags=set(tags)&TAGS
        if STAGE.get() == 'json_repair': self.tags.add('json_repair')
        self.values=(None,)*5; self.cost=None; self.unit=''; self.source=''; self.finish=None
        self.outcome='incomplete'; self.done=False; self.error=False; self.saved=False

    def observe(self,data):
        try:
            d=_dict(data)
            vals,cost,unit,source=extract_usage(self.provider,d,self.route)
            # SSE usage is a cumulative snapshot, not a delta. Keep the latest
            # valid field, not the sum of repeated events or null placeholders.
            self.values=tuple(old if new is None else new for old,new in zip(self.values,vals))
            if cost is not None: self.cost,self.unit,self.source=cost,unit,source
            choices=d.get('choices')
            finish=d.get('stop_reason',d.get('stopReason'))
            if isinstance(choices,list) and choices and isinstance(choices[0],dict):
                choice=choices[0]; finish=choice.get('finish_reason') or finish
                msg=_dict(choice.get('delta')) or _dict(choice.get('message'))
                if msg.get('tool_calls'): self.tags.add('tool')
                if msg.get('refusal'): self.error=True
            candidates=d.get('candidates')
            if isinstance(candidates,list) and candidates and isinstance(candidates[0],dict):
                finish=candidates[0].get('finishReason') or finish
            if isinstance(finish,str) and finish in FINISHES: self.finish=finish
            if finish == 'tool_calls': self.tags.add('tool')
            if d.get('error') or self.finish in ('content_filter','SAFETY','RECITATION','guardrail_intervened','error'):
                self.error=True
            if self.route=='unified' and _dict(d.get('aiRecord')).get('status') not in ('SUCCESS',): self.error=True
        except (TypeError,ValueError,OverflowError,RecursionError):
            # The meter must never affect parsing/delivery by the actual provider.
            pass

    def save(self, outcome=None):
        if self.saved or self.ledger is None: return
        self.saved=True
        try:
            self.ledger.record(call_id=self.id,request_id=self.request_id,at=self.at,provider=self.provider,model=self.model,
                feature=_feature(self.tags),outcome=outcome or self.outcome,finish=self.finish,values=self.values,
                cost=self.cost,unit=self.unit,source=self.source)
        except Exception:
            self.ledger._warn()


def _classify(url, kwargs):
    # Never persist or log the URL or request payload. Inspect only fixed route
    # suffixes and structural flags, not message text or attachment bytes.
    path=str(url).split('?',1)[0].rstrip('/')
    payload=_dict(kwargs.get('json'))
    ctx=CONTEXT.get(); context_tags=set(ctx[1]) if ctx else set()
    if path.endswith('/models') or path=='models': return {'models'},'models'
    if path.endswith('/assets') or path=='assets':
        asset=_dict(kwargs.get('files')).get('asset')
        name=asset[0] if isinstance(asset,(tuple,list)) and asset and isinstance(asset[0],str) else ''
        return {'upload','image' if name.rsplit('.',1)[-1].lower() in ('png','jpg','jpeg','gif','webp') else 'document'},'upload'
    if path.endswith('/chat-with-ai') or path=='chat-with-ai':
        prompt=_dict(payload.get('promptObject')); attachments=_dict(payload.get('attachments')) or _dict(prompt.get('attachments'))
        tags={'unified'} | (context_tags & {'youtube','json','local_attachment'})
        if _dict(_dict(prompt.get('settings')).get('webSearchSettings')).get('webSearch') is True: tags.add('search')
        if attachments.get('images'): tags.add('image')
        if attachments.get('files'): tags.add('document')
        return tags,'unified'
    tags={'text'} | (context_tags & {'json','local_attachment','image','document'})
    if _dict(payload.get('response_format')).get('type') in ('json_object','json_schema'): tags.add('json')
    messages=payload.get('messages')
    if isinstance(messages,list) and any(isinstance(m,dict) and m.get('role')=='tool' for m in messages): tags.add('tool')
    if STAGE.get()=='json_repair': tags={'text','json','json_repair'}
    return tags,'chat'


class _StreamView:
    def __init__(self,response,call): self.response,self.call=response,call
    def __getattr__(self,key): return getattr(self.response,key)
    async def aiter_lines(self):
        async for line in self.response.aiter_lines():
            try:
                if line.startswith('data:'):
                    raw=line[5:].strip()
                    if raw=='[DONE]': self.call.done=True
                    elif len(raw)<=1_000_000 and any(x in raw for x in ('"usage"','"finish_reason"','"error"','"tool_calls"','"refusal"')):
                        event=json.loads(raw); self.call.observe(event)
            except Exception:
                # Observation never prevents the existing adapter from seeing a frame.
                pass
            yield line


class MeteredClient:
    """Transparent wrapper for the existing httpx call sites; no new HTTP calls."""
    def __init__(self, client, ledger, provider, model):
        self.inner,self.ledger,self.provider,self.model=client,ledger,provider,model
    def __getattr__(self,key): return getattr(self.inner,key)
    async def _send(self, method, url, **kwargs):
        tags,route=_classify(url,kwargs)
        call=Call(self.ledger,self.provider,self.model,tags,route)
        try:
            response=await getattr(self.inner,method)(url,**kwargs)
            # The existing post/get has already read the response. Bounded second
            # parse avoids changing the provider's response object or semantics.
            try:
                if len(response.content)<=1_000_000:
                    try: call.observe(response.json())
                    except (ValueError,TypeError,RecursionError): call.error=True
            except Exception:
                call.ledger._warn()
            call.outcome='ok' if 200<=response.status_code<300 and not call.error else 'error'
            return response
        except BaseException as exc:
            call.outcome='cancelled' if type(exc).__name__=='CancelledError' else 'error'
            raise
        finally:
            call.save()
    async def post(self,url,**kwargs): return await self._send('post',url,**kwargs)
    async def get(self,url,**kwargs): return await self._send('get',url,**kwargs)
    @asynccontextmanager
    async def stream(self,method,url,**kwargs):
        tags,route=_classify(url,kwargs)
        call=Call(self.ledger,self.provider,self.model,tags,route)
        try:
            async with self.inner.stream(method,url,**kwargs) as response:
                call.error=not 200<=response.status_code<300
                if call.error and response.is_stream_consumed:
                    try:
                        if len(response.content)<=1_000_000: call.observe(response.json())
                    except (ValueError,TypeError,httpx.ResponseNotRead,RecursionError): pass
                yield _StreamView(response,call)
            call.outcome='error' if call.error else 'ok' if call.done and call.finish else 'incomplete'
        except BaseException as exc:
            call.outcome='cancelled' if type(exc).__name__=='CancelledError' else 'error'
            raise
        finally:
            call.save()


def attach_meter(adapter, ledger, provider, model):
    """Attach only to actual built-in HTTP clients. Local fake providers remain usable."""
    if ledger is None: return
    try: adapter.usage_meter=ledger
    except (AttributeError,TypeError): return
    # The private reference adapter has a public format_json method.
    # Wrap it without changing its API or counting the parent call.
    formatter=getattr(adapter,'format_json',None)
    if provider=='onemin' and callable(formatter) and not getattr(adapter,'_meter_formatter_wrapped',False):
        adapter.format_json=json_repair(formatter)
        adapter._meter_formatter_wrapped=True
    for name in ('client','extra'):
        client=getattr(adapter,name,None)
        if isinstance(client,httpx.AsyncClient): setattr(adapter,name,MeteredClient(client,ledger,provider,model))


def format_report(r, *, zh=False, detailed=False):
    """Human-readable view of the existing report; CSV and accounting remain unchanged."""
    def tr(zh_text, en_text):
        return zh_text if zh else en_text

    def fmt(v):
        if isinstance(v, float):
            return f'{v:,.2f}' if not v.is_integer() else f'{v:,.0f}'
        return f'{v:,}'

    labels = dict(zip(METRICS, ('輸入 Token', '輸出 Token', '總 Token', '快取 Token', '推理 Token') if zh else
                      ('Input tokens', 'Output tokens', 'Total tokens', 'Cached tokens', 'Reasoning tokens')))
    gen, full = r['generation_calls'], r['generation_complete']
    other = r['calls'] - gen
    period = r['start'] if r['start'] == r['end'] else f"{r['start']} – {r['end']}"
    lines = [tr('**API 用量統計**', '**API usage report**'), f'{period} (UTC)',
             tr(f"提問 {r['questions']:,} 次 · API 呼叫 {r['calls']:,} 次",
                f"Questions: {r['questions']:,} · API attempts: {r['calls']:,}"),
             tr(f'模型生成 {gen:,} 次 · 其他 API 呼叫 {other:,} 次',
                f'Generation: {gen:,} · Other API attempts: {other:,}'),
             tr(f'模型生成用量完整率：{full:,}/{gen:,}（{100*full/gen:.1f}%）',
                f'Generation token completeness: {full:,}/{gen:,} ({100*full/gen:.1f}%)') if gen else
             tr('尚無模型生成樣本。', 'No generation samples yet.')]
    # Group identifiers are validated storage metadata; show only the leading models here.
    models = list(dict.fromkeys((p,m) for p,m,*_ in r['groups']))
    if models:
        lines.append(tr('主要供應商／模型：', 'Leading provider/model: ') +
                     ' · '.join(f'`{p}/{m}`' for p,m in models[:3]) + (' …' if len(models)>3 else ''))
    lines.extend(['', tr('**Token（已回傳合計）**', '**Tokens (reported sums)**')])
    missing = []
    for name in METRICS:
        s = r['metrics'][name]
        if not s['known']:
            missing.append(labels[name]); continue
        # Known sample counts make partial or provider-dependent fields interpretable.
        lines.append(tr(f"{labels[name]}：{fmt(s['sum'])}（{s['known']:,} 筆）",
                        f"{labels[name]}: {fmt(s['sum'])} ({s['known']:,} samples)"))
    if not r['costs']:
        missing.append(tr('費用／Credits', 'Cost/credits'))
    if missing:
        lines.append(tr('未回傳：', 'Not reported: ') + ('、' if zh else ', ').join(missing))
    for unit,source,n,cost in r['costs']:
        lines.append(tr(f'已回傳費用：{cost:.10g} {unit}（{n:,} 筆）',
                        f'Reported cost: {cost:.10g} {unit} ({n:,} samples)'))
    if r['costs']:
        lines.append(tr('費用僅涵蓋已回傳樣本。', 'Costs cover reported samples only.'))
    lines.append(tr(f"上游未成功／未完成：{r['failed']:,} · 本次程序統計寫入失敗：{r['write_failures_this_process']:,}",
                    f"Non-success/incomplete: {r['failed']:,} · Dropped writes (this process): {r['write_failures_this_process']:,}"))
    if not detailed:
        return '\n'.join(lines)

    lines.extend(['', tr('**詳細統計**', '**Detailed statistics**'),
                  tr(f"所有 API 呼叫的完整 Token 回傳：{r['complete']:,}/{r['calls']:,}；保留明細 {r['retained']:,} 筆",
                     f"All API attempts with complete tokens: {r['complete']:,}/{r['calls']:,}; retained detail: {r['retained']:,}") if r['calls'] else
                  tr('尚無 API 呼叫。', 'No API attempts yet.')])
    rank_missing = False
    for name in METRICS:
        s = r['metrics'][name]
        if not s['known']:
            continue
        values = [(tr('平均', 'Mean'), s['average']), (tr('中位數', 'Median'), s['median']),
                  ('P90', s['p90']), ('P95', s['p95']), (tr('最大值', 'Max'), s['max'])]
        rank_missing |= any(s[k] is None for k in ('median','p90','p95'))
        lines.append(f"{labels[name]}：" + ' · '.join(f'{label} {fmt(value)}' for label,value in values if value is not None))
    if rank_missing:
        lines.append(tr('部分已回傳明細不齊，相關中位數與百分位數不顯示。',
                        'Some reported detail is no longer retained; unavailable medians/percentiles are omitted.'))
    for unit,source,n,cost in r['costs']:
        lines.append(tr(f'費用來源：{source}（{unit}）', f'Cost source: {source} ({unit})'))
    if r['groups']:
        lines.append(tr('**供應商／模型／功能（前 20 組）**', '**Provider/model/feature (top 20)**'))
        for p,m,f,c,full,n,total in r['groups']:
            tokens = tr(f'{fmt(total)} Token（{n:,} 筆）', f'{fmt(total)} tokens ({n:,} samples)') if n else tr('無 Token 回傳', 'No tokens reported')
            lines.append(f'`{p}/{m}` [{f}] — ' + tr(f'{c:,} 次；{tokens}', f'{c:,} calls; {tokens}'))
    return '\n'.join(lines)


def request_tags(*, json_output=False, youtube=False, local_text=False, remote_names=()):
    tags=set()
    if json_output: tags.add('json')
    if youtube: tags.add('youtube')
    if local_text: tags.add('local_attachment')
    for name in remote_names:
        tags.add('image' if name.rsplit('.',1)[-1].lower() in ('png','jpg','jpeg','gif','webp') else 'document')
    return tags
