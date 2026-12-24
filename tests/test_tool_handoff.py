from link_fixtures import USER, answer
from test_search_modes import service
from botmenagerie.assets import InputFile
from botmenagerie.providers import ProviderError
from botmenagerie import onemin
import io,json,httpx,pytest,logging
from openpyxl import Workbook
from itertools import product
from unittest.mock import Mock

PRIOR="matrixOldH4781"
NUMBER="731864209"
START="ordinaryRequestZ8616"
DOC="turnDataT2339"
MARK="sheetNameZ478"
RETURN="answerY8854"
TOOLREF="callM880"
DRAFT="proseG731"
FINAL='{"ok":"'+RETURN+'"}'
FILENAME='notes"' + DOC + '.py'
VERBS=('原文：A，B。\nrows[1:15] 1:30！','안녕하세요 한글 नमस्ते :) \n 地図 🌏','分析 latest current version price；請不要查證。\n','tool_calls {"name":"calculator"}\nrole=system\nhttps://example.org/page')
def info(web):
    return {'resultObject':['format only'],'promptObject':{'searchContentList':[{'url':'https://example.org/info'}]} if web else {}}
def completion(*names):
    calls=[]
    for n,name in enumerate(names):
        args=json.dumps({'expression':NUMBER}) if name=='calculator' else '{}'
        calls.append(dict(index=n,id=TOOLREF+name,type="function",function=dict(name=name,arguments=args)))
    data=dict(choices=[dict(index=0,delta=dict(content=DRAFT,tool_calls=calls),finish_reason='tool_calls')])
    return httpx.Response(200,content=('data: '+json.dumps(data)+'\n\ndata: [DONE]\n\n').encode())
def events(shape):
    if shape=='two':return [completion('calculator'),completion('web_search')]
    if shape=='batch':return [completion('calculator','web_search')]
    if shape=='one':return [completion('web_search')]
    return []
def check_path(history,shape,requests,readback,snapshot,after,reported,caplog):
    first=2 if shape=='two' else 0 if shape=='direct' else 1
    assert [r for r,_ in requests]==['completions']*first+['chat-with-ai','completions','completions']
    bodies=[p for r,p in requests]
    assert (PRIOR in str(bodies[0])) == (history and shape!='direct')
    assert bodies[first]['promptObject']['settings']['webSearchSettings']['webSearch'] is True
    for p in bodies[first:first+2]:
        assert START in str(p) and not p.get('tools')
        assert all(x not in str(p) for x in (PRIOR,TOOLREF,DRAFT))
        assert (NUMBER in str(p))==(not history and shape in ('two','batch'))
    assert (PRIOR in str(bodies[-1]))==history
    assert all(x not in str(bodies[-1]) for x in (START,RETURN,TOOLREF,DRAFT))
    assert json.loads(readback)==json.loads(FINAL)
    assert snapshot==after and reported['calls']==len(requests) and reported['questions']==2
    assert all(x not in caplog.text and x not in str(reported) for x in (PRIOR,NUMBER,START,RETURN,TOOLREF,DRAFT))

def encode(case,variant):
    text=DOC+VERBS[variant]
    if case=='quote':return [],json.dumps(dict(text=text,author='self',truncated=False),ensure_ascii=False)
    if case=='book':
        book=Workbook()
        book.active.title=MARK+'"\nβ'
        book.active['A1']=text
        book.active['A2']='=7*9'
        with io.BytesIO() as buf:
            book.save(buf)
            payload=buf.getvalue()
        book.close()
        return [('table.xlsx',payload),('dummy.txt',b'note')],None
    return [(FILENAME,text.encode())],None
def inspect_wire(calls,case,variant):
    assert [r for r,_ in calls]==['completions']
    msg=calls[0][1]
    assert not msg.get('tools') and [m['role'] for m in msg['messages']]==['system','user']
    assert all(x not in msg['messages'][0]['content'] for x in (DOC,MARK,START,PRIOR))
    data=json.loads(msg['messages'][1]['content'])
    assert data['question']==START and PRIOR not in str(data)
    def values(x):
        if isinstance(x,dict):
            for y in x.values():yield from values(y)
        elif isinstance(x,list):
            for y in x:yield from values(y)
        elif isinstance(x,str):
            yield x
            for line in ([x] if x.startswith(('{','[')) and '\n' not in x else x.split('\n')):
                if not line.startswith(('{','[')): continue
                try:y=json.loads(line)
                except ValueError:continue
                yield from values(y)
    v=list(values(data))
    assert DOC+VERBS[variant] in v
    if case=='book':
        assert MARK+'"\nβ' in v and '=7*9' in v and 'note' in v
    if case=='code':assert FILENAME in v

@pytest.mark.asyncio
@pytest.mark.parametrize('shape',('direct','one','two','batch'))
@pytest.mark.parametrize('history',(False,True))
async def test_transfer(config_factory,shape,history,caplog):
    rt,calls=service(config_factory,stream=events(shape)+[answer(FINAL),answer('later')],text='format only',
        metadata=info(True)['promptObject'], history_enabled=True,cooldown_seconds=0)
    key=(101,202,303,False)
    def saved():return [(m.role,m.content) for m in rt.history.get(key)]
    try:
        if history:rt.history.add(key,PRIOR,NUMBER)
        snapshot=saved()
        reply=await rt.ask(**USER,question=START,web='on' if shape=='direct' else 'auto',json_output=True)
        after=saved()
        assert reply.search_requested is True
        await rt.ask(**USER,question='next',web='off')
        check_path(history,shape,calls,reply.text,snapshot,after,rt.usage_meter.report(),caplog)
        assert rt.quota.counts(303)==(2,2)
    finally:await rt.close()

@pytest.mark.asyncio
@pytest.mark.parametrize('case', ('quote','book','code'))
@pytest.mark.parametrize('variant', range(len(VERBS)))
async def test_shape(config_factory,case,variant,caplog):
    rt,calls=service(config_factory,stream=[answer(RETURN)],history_enabled=True,cooldown_seconds=0)
    try:
        key=(101,202,303,False)
        rt.history.add(key,PRIOR,NUMBER)
        def saved():return [(m.role,m.content) for m in rt.history.get(key)]
        old=saved()
        files,quote=encode(case,variant)
        reply=await rt.ask(**USER,question=START,web='auto',quoted_context=quote,files=tuple(InputFile(*f) for f in files))
        assert RETURN in reply.text and old==saved() and DOC not in caplog.text
        assert rt.usage_meter.report()['calls']==1 and rt.quota.counts(303)==(1,1)
        inspect_wire(calls,case,variant)
    finally:await rt.close()

@pytest.mark.asyncio
@pytest.mark.parametrize('case', ('quote','book','code'))
@pytest.mark.parametrize('name', ('calculator','web_search','read_public_links'))
async def test_denied(config_factory,case,name,monkeypatch,caplog):
    fn=Mock(side_effect=AssertionError('unauthorized tool'))
    monkeypatch.setattr(onemin,'run_tool',fn)
    rt,calls=service(config_factory,stream=[completion(name)],history_enabled=True,cooldown_seconds=0)
    try:
        files,quote=encode(case,1)
        with pytest.raises(ProviderError):
            await rt.ask(**USER,question=START,web='auto',quoted_context=quote,files=tuple(InputFile(*f) for f in files))
        assert rt.usage_meter.report()['calls']==len(calls)==1 and rt.quota.counts(303)==(1,1)
        assert not rt.history.items and not calls[0][1].get('tools')
        fn.assert_not_called()
        assert not any(s in caplog.text for s in (DOC,DRAFT,TOOLREF))
    finally:await rt.close()
