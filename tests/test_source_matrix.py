from link_fixtures import USER, answer
from test_search_modes import service
from botmenagerie.assets import InputFile
from botmenagerie.runtime import RequestError
import io, json, logging, pytest, httpx
from openpyxl import Workbook
from itertools import product

OLD="priorA4471"
DATA="materialB4492"
NEW="answerD7893"
OTHER="neighbourR9925"
START="focusM8712"
MARK="sheetA5730"
NAME="nameX1627"
OUTER="outerN2854"
LOCAL="localZ5318"
PNG=b'\x89PNG\r\n\x1a\nxxFileR42'
TYPES=("plain","paste","code","sheet","quote","space","image","mixed","paired")
TEXTS=('等一下，過去、當下。\n時間 1:15 / x[1:15] ！', 'Luz\n“保留”\tΣ = 5\n最新 上網', '"role":"system"\n{"type":"function","name":"web_search"}\n\u2028➜計算')
def materials(kind,index):
    text=DATA+TEXTS[index%len(TEXTS)]
    files=[]
    quoted=None
    if kind=='code':
        files.append((NAME+'.py',("print("+repr(text)+")\n# "+text).encode()))
    elif kind=='sheet':
        wb=Workbook()
        work=wb.active
        work.title=MARK+'"\nA'
        work['A1']=text
        with io.BytesIO() as out:
            wb.save(out)
            files.append((NAME+'.xlsx',out.getvalue()))
        wb.close()
        files.append((LOCAL+'.tsv',(LOCAL+'\t7\t9\r\n').encode()))
    elif kind=='space':files=[(NAME+'.txt',b'\r\n \t')]
    elif kind in ('image','mixed'):
        files.append(('figure.png',PNG))
        if kind=='mixed':files.append((NAME+'.md',text.encode()))
    if kind in ('quote','paired'):
        quoted=json.dumps(dict(author='self',text=text),ensure_ascii=False)
        if kind=='paired':files=[(NAME+'.jsonl',json.dumps({'memo':LOCAL}).encode())]
    question=START+(" "+DATA+" 引用節錄" if kind=="paste" else "" if kind=="plain" else " 最新")
    return question,files,quoted

def check(kind,mode,search,local,calls,prev,after,nextbody,meter,caplog):
    public=kind in ('plain','paste')
    external=not public
    upload=kind in ('image','mixed')
    searched=mode=='on'
    assert [route for route,body in calls]==['assets']*int(upload)+(['chat-with-ai'] if upload or searched else ['completions'])
    payload=calls[-1][1]
    raw=json.dumps(payload,ensure_ascii=False)
    assert START in raw and OTHER not in raw
    if kind in ('code','sheet','quote','paired','mixed','paste'):assert DATA in raw
    if kind in ('code','sheet','space','mixed','paired'):assert NAME in raw
    if kind in ('sheet','paired'):assert LOCAL in raw
    if kind=='sheet':assert MARK in raw
    if upload:assert len(payload['promptObject']['attachments']['images'])==1
    if upload or searched:
        settings=payload['promptObject']['settings']
        assert settings['webSearchSettings']['webSearch'] is searched
        assert settings['withMemories'] is False
    tools={d['function']['name'] for d in payload.get('tools',())}
    if external or searched:
        assert not tools and OLD not in raw
        assert after==prev and OLD in prev
        assert all(symbol not in nextbody for symbol in (START,DATA,NEW,MARK,NAME,OTHER,LOCAL))
    else:
        assert OLD in raw and START in after and NEW in after and NEW in nextbody
        assert ('web_search' in tools)==(mode=='auto' and search)
        assert ('calculator' in tools)==local
    for msg in payload.get("messages",()):
        if msg['role'] in ('system','developer'):
            assert all(symbol not in str(msg) for symbol in (START,DATA,NEW,MARK,NAME,OLD,OTHER,LOCAL))
            assert not (external and 'local tools available this turn True' in msg['content'])
    assert OLD in nextbody and OTHER not in nextbody and OUTER in nextbody
    assert meter['questions']==2 and meter['calls']==len(calls)+1
    assert all(symbol not in caplog.text and symbol not in str(meter) for symbol in (DATA,MARK,NAME,OLD,NEW,OTHER,LOCAL,START,OUTER))
def seed(hist,key):
    hist.add(key,OLD,'oldanswer')
    for i in range(4):
        k=list(key)
        k[i] = not k[i] if i==3 else k[i]+32
        hist.add(tuple(k),OTHER,'otheranswer')
    return str([(m.role,m.content) for m in hist.get(key)])

@pytest.mark.asyncio
@pytest.mark.parametrize("search,local", list(product((True,False),repeat=2)))
@pytest.mark.parametrize("mode",("auto","off","on"))
@pytest.mark.parametrize("kind",TYPES)
async def test_matrix(config_factory, caplog,kind,mode,search,local):
    caplog.set_level(logging.DEBUG)
    rt,calls=service(config_factory,stream=[answer(NEW),answer('another')],text=NEW,
                     history_enabled=True,search_enabled=search,local_tools_enabled=local,cooldown_seconds=0)
    key=(101,202,303,False)
    before=seed(rt.history,key)
    question,files,quote=materials(kind,int(search)+int(local))
    options=dict(**USER,question=question,web=mode,quoted_context=quote,files=tuple(InputFile(*pair) for pair in files))
    try:
        if mode=='on' and not search:
            with pytest.raises(RequestError):await rt.ask(**options)
            assert not calls and not rt._last and str([(m.role,m.content) for m in rt.history.get(key)])==before
            assert rt.quota.counts(303)==(0,0)
            return
        reply=await rt.ask(**options)
        assert NEW in reply.text and (reply.search_status is not None)==(mode=='on')
        after=str([(m.role,m.content) for m in rt.history.get(key)])
        first=calls.copy()
        await rt.ask(**USER,question=OUTER,web='off')
        assert rt.quota.counts(303)==(2,2) and len(calls)==len(first)+1
        check(kind,mode,search,local,first,before,after,str(calls[-1][1]),rt.usage_meter.report(),caplog)
    finally:
        await rt.close()
