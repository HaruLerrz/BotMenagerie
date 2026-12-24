from dataclasses import replace
import pytest
from botmenagerie.runtime import AccessError
from link_fixtures import USER,answer
from test_search_modes import service
from test_search_decisions import request,tool,counted
pytestmark=pytest.mark.asyncio
@pytest.mark.parametrize('mode',['on','auto'])
@pytest.mark.parametrize('owner',['adapter','runtime'])
@pytest.mark.parametrize('field',['search_enabled','extra_enabled'])
async def test_revoke_at_repair(config_factory,monkeypatch,mode,owner,field):
    stream=[request(tool())] if mode=='auto' else []
    routes=['completions','chat-with-ai'] if mode=='auto' else ['chat-with-ai']
    rt,calls=service(config_factory,stream=stream+[answer('{"unexpected":"repaired"}')],text='bad json')
    target=rt if owner=='runtime' else rt.provider
    acquire=rt.provider._acquire
    async def change():
        await acquire()
        if len(calls)==len(routes):target.cfg=replace(target.cfg,**{field:False})
    monkeypatch.setattr(rt.provider,'_acquire',change)
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER,question='翻譯天氣',web=mode,json_output=True)
        assert [r for r,_ in calls]==routes
        counted(rt,calls,len(routes))
        assert not rt.history.items
    finally:await rt.close()

from test_search_decisions import names
from test_page_access import Batch, OPEN, PRIVATE
from test_search_decisions import QUESTION
WORDS='請不要儲存!!!! 💦💦 對不起對不起 \n\n程式碼 `rows[1:15]`。'
TOPIC='翻譯 weathering 和「天氣」，不要搜尋。'
VIDEO=' https://youtu.be/weather1234'
def evidence(monkeypatch,path):
    monkeypatch.setenv('YOUTUBE_EVIDENCE_DIR',str(path))
    for k in ('YOUTUBE_PUBLIC_METADATA','YOUTUBE_DATA_API_KEY'):
        monkeypatch.delenv(k,raising=False)
def verify_video(calls,mode):
    assert [name for name,_ in calls]==['chat-with-ai']
    p=calls[0][1]['promptObject']
    assert p['settings']['webSearchSettings']['webSearch'] is (mode=='on')
    assert not names(calls[0][1])
def verify_pages(payloads,history,reply,result,kind):
    assert len(payloads)==2 and not history
    assert names(payloads[0])=={'read_public_links'} and not names(payloads[1])
    assert OPEN in str(payloads[1]) and OPEN not in str(payloads[0])
    assert len(result.results)==len(result.session.calls)==2
    assert result.results[0].status==kind and not result.results[0].text
    assert PRIVATE not in str((payloads,history,reply)) and WORDS in reply
def second(calls,mode):
    assert [r for r,_ in calls]==['completions','completions']
    assert all(('web_search' in names(p))==(mode=='auto') for _,p in calls)
    assert [m['content'] for m in calls[-1][1]['messages'] if m['role']=='assistant']==[WORDS]

from link_fixtures import selection
from botmenagerie import runtime

@pytest.mark.parametrize('mode',['on','off','auto'])
async def test_video_and_text(config_factory,mode,tmp_path,monkeypatch):
    evidence(monkeypatch,tmp_path)
    rt,calls=service(config_factory,stream=[answer('完成。')],text=WORDS,history_enabled=True,cooldown_seconds=0)
    try:
        reply=await rt.ask(**USER,question=TOPIC+VIDEO,web=mode)
        counted(rt,calls,1)
        verify_video(calls,mode)
        assert WORDS in reply.text and not rt.history.items
        await rt.ask(**USER,question=TOPIC,web='off')
        assert rt.usage_meter.report()['questions']==rt.usage_meter.report()['calls']==len(calls)==2
        assert WORDS not in str(calls[-1][1]) and 'weather1234' not in str(calls[-1][1])
    finally:await rt.close()

@pytest.mark.parametrize('mode',['off','auto'])
async def test_text_and_memory(config_factory,mode):
    rt,calls=service(config_factory,stream=[answer(WORDS),answer('完成。')],history_enabled=True,cooldown_seconds=0)
    try:
        reply=await rt.ask(**USER,question=TOPIC,web=mode)
        assert WORDS==reply.text
        await rt.ask(**USER,question='再說一次',web=mode)
        assert rt.usage_meter.report()['questions']==rt.usage_meter.report()['calls']==len(calls)==2
        second(calls,mode)
    finally:await rt.close()

@pytest.mark.parametrize('kind',['access_denied','requires_js'])
async def test_mixed_read(config_factory,monkeypatch,kind):
    rt,calls=service(config_factory,stream=[selection((1,2)),answer(WORDS)],model='qwen3.7-flash',url_read_enabled=True,history_enabled=True)
    batch=Batch(kind,True,layered=True)
    monkeypatch.setattr(runtime,'read_public_links',batch.read)
    try:
        reply=await rt.ask(**USER,question=TOPIC+' '+' '.join(batch.urls),auto_links=True)
        counted(rt,calls,2)
        verify_pages([p for _,p in calls],rt.history.items,reply.text,batch,kind)
    finally:await rt.close()
