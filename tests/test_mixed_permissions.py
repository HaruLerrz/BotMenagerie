from dataclasses import replace
from unittest.mock import AsyncMock
import pytest
from botmenagerie import runtime
from botmenagerie.runtime import AccessError,RequestError
from link_fixtures import USER
from test_search_modes import service
from test_search_decisions import counted
pytestmark=pytest.mark.asyncio
VIDEO='天氣 https://youtu.be/weather1234'

@pytest.mark.parametrize('field',['search_enabled','youtube_enabled'])
async def test_disable_after_unified(config_factory,monkeypatch,field):
    rt,calls=service(config_factory)
    notes=AsyncMock(side_effect=AssertionError('unexpected evidence read'))
    monkeypatch.setattr(runtime,'video_notes',notes)
    real=rt.provider.complete_advanced
    async def wrapped(*a,**kw):
        reply=await real(*a,**kw)
        rt.cfg=replace(rt.cfg,**{field:False})
        return reply
    monkeypatch.setattr(rt.provider,'complete_advanced',wrapped)
    try:
        with pytest.raises(AccessError):
            await rt.ask(**USER,question=VIDEO,web='on')
        counted(rt,calls,1)
        assert calls[0][0]=='chat-with-ai' and not rt.history.items
        assert calls[0][1]['promptObject']['settings']['webSearchSettings']['webSearch'] is True
        notes.assert_not_awaited()
    finally:await rt.close()

@pytest.mark.parametrize('mode',['off','auto'])
async def test_only_video(config_factory,monkeypatch,mode,tmp_path):
    monkeypatch.setenv('YOUTUBE_EVIDENCE_DIR',str(tmp_path))
    monkeypatch.delenv('YOUTUBE_PUBLIC_METADATA',raising=False)
    monkeypatch.delenv('YOUTUBE_DATA_API_KEY',raising=False)
    rt,calls=service(config_factory,search_enabled=False)
    try:
        reply=await rt.ask(**USER,question=VIDEO,web=mode)
        counted(rt,calls,1)
        assert calls[0][0]=='chat-with-ai' and not rt.history.items
        assert calls[0][1]['promptObject']['settings']['webSearchSettings']['webSearch'] is False
        assert 'result' in reply.text
    finally:await rt.close()

async def test_conflict(config_factory,monkeypatch):
    rt,calls=service(config_factory,model='qwen3.7-flash',url_read_enabled=True)
    reader=AsyncMock(side_effect=AssertionError('unexpected read'))
    monkeypatch.setattr(runtime,'read_public_links',reader)
    try:
        with pytest.raises(RequestError):
            await rt.ask(**USER,question='最新天氣 https://example.org/latest',web='on',read_links=True)
        reader.assert_not_awaited()
        assert rt.quota.counts(303)==(0,0) and not rt._last and not calls and not rt.history.items
    finally:await rt.close()
