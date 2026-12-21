import json,sys,tempfile,time,uuid,sqlite3
from pathlib import Path
from datetime import datetime,timedelta,timezone
try:
    from botmenagerie.usage_meter import Ledger
except ModuleNotFoundError:
    from usage_meter import Ledger


def peak_rss_kib():
    """Keep all database checks portable. Only report RSS with a known unit."""
    if sys.platform not in ('linux', 'darwin'):
        return None
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak // 1024 if sys.platform == 'darwin' else peak


def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'usage.sqlite3'; db=sqlite3.connect(p);db.execute('CREATE TABLE usage(day TEXT,uid TEXT,n INTEGER,PRIMARY KEY(day,uid))');db.execute("INSERT INTO usage VALUES('2026-12-15','synthetic',9)");db.commit();db.close()
        now=[datetime(2026,12,15,tzinfo=timezone.utc)]; l=Ledger(p,clock=lambda:now[0]); start=time.perf_counter()
        for i in range(120000):
            l.record(call_id=uuid.uuid4().hex,request_id=uuid.uuid4().hex,at=now[0],provider='onemin' if i%2 else 'openrouter',model='synthetic-model',feature='text' if i%5 else 'search+unified',outcome='ok',finish='stop',values=(1200,500,1700,None,None) if i%5 else (None,)*5)
        elapsed=time.perf_counter()-start; start=time.perf_counter(); report=l.report(30,True); query=time.perf_counter()-start
        assert report['calls']==120000 and report['retained']<=100000 and report['metrics']['total_tokens']['sum']==96000*1700 and report['metrics']['total_tokens']['p95'] is None
        assert l.failures==0; l.close(); sizes={q.name:q.stat().st_size for q in Path(d).iterdir()}
        now[0]+=timedelta(days=30); l=Ledger(p,clock=lambda:now[0]); assert l.db.execute('SELECT COUNT(*) FROM meter_calls').fetchone()[0]==0; assert l.db.execute('SELECT SUM(calls) FROM meter_daily').fetchone()[0]==120000;assert l.db.execute('SELECT n FROM usage').fetchone()[0]==9
        free=l.db.execute('PRAGMA freelist_count').fetchone()[0];pages=l.db.execute('PRAGMA page_count').fetchone()[0]; l.close()
        print(json.dumps(dict(calls=120000,retained=report['retained'],known=report['metrics']['total_tokens']['known'],sum=report['metrics']['total_tokens']['sum'],insert_seconds=round(elapsed,3),report_seconds=round(query,3),closed_sizes_bytes=sizes,after_cleanup_bytes=p.stat().st_size,free_pages=free,total_pages=pages,peak_rss_KiB=peak_rss_kib(),python=sys.version.split()[0])))
if __name__=='__main__':main()
