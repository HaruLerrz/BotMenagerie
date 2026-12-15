"""Managed-role interaction: local, credential-free regression."""
from dataclasses import replace
from types import SimpleNamespace as NS
import pytest
from botmenagerie.routing import managed_bot_role_mentions, strip_bot_mentions
from botmenagerie.discord_bot import build_client
from botmenagerie.runtime import Runtime, Quota
from test_parity import Message, FakeProvider, fake_discord
from test_threads import threaded, Thread
from test_access_reply import reference
import sys


def attach_role(m, *, rid=555, owner=999, managed=True, guild_id=None, text='<@&555> hello', direct=False):
    m.content = text
    m.mentions = [NS(id=999)] if direct else []
    m.role_mentions = [NS(id=rid, managed=managed, guild=NS(id=m.guild.id if guild_id is None else guild_id), tags=NS(bot_id=owner))]
    return m


@pytest.mark.parametrize('kwargs,enabled,expected', [({}, True, (555,)), ({}, False, ()),
    ({'owner':998}, True, ()), ({'managed':False}, True, ()), ({'guild_id':404}, True, ()),
    ({'text':'hello'}, True, ()), ({'text':''}, True, ()), ({'rid':101,'text':'<@&101>'}, True, ()),
    ({'owner':None}, True, ())])
def test_metadata_and_text(kwargs, enabled, expected):
    m=attach_role(Message(), **kwargs)
    assert managed_bot_role_mentions(m,999,content_enabled=enabled)==expected


def test_strip_only_own_role_and_account():
    assert strip_bot_mentions('<@999><@!999><@&555> hello <@&556>',999,(555,))=='hello <@&556>'


@pytest.mark.asyncio
async def test_role_event_single_generation_and_quotes(config, monkeypatch):
    fake_discord(monkeypatch)
    monkeypatch.setattr(sys.modules['discord'],'Thread',Thread,raising=False)
    cfg=replace(config,allow_members=True,message_content_intent=True,cooldown_seconds=0)
    p=FakeProvider(); rt=Runtime(cfg,p,quota=Quota(':memory:')); client=build_client(cfg,rt)
    try:
        m=attach_role(Message(uid=707)); await client.on_message(m)
        assert len(p.calls)==1 and p.calls[-1][2]=='hello'
        n=attach_role(Message(uid=707),text='<@999> <@&555> hello',direct=True)
        await client.on_message(n); assert len(p.calls)==2 and p.calls[-1][2]=='hello'
        t=attach_role(threaded(uid=707)); reference(t,text='quoted text'); await client.on_message(t)
        assert len(p.calls)==3 and 'quoted text' in p.calls[-1][2]
        assert not p.calls[-1][1]
        for n in (attach_role(Message(uid=707),owner=998), attach_role(Message(uid=707),managed=False),
                  attach_role(Message(uid=707,bot=True)), attach_role(Message(uid=707,webhook=1)),
                  attach_role(threaded(uid=707,archived=True))):
            await client.on_message(n); n.reply.assert_not_awaited()
        assert rt.quota.counts(707)==(3,3)
    finally: await client.close()


@pytest.mark.asyncio
async def test_role_hint_cooldown_and_access(config, monkeypatch):
    fake_discord(monkeypatch)
    cfg=replace(config,allow_members=True,allowed_role_id=606,message_content_intent=True,cooldown_seconds=0)
    p=FakeProvider(); rt=Runtime(cfg,p,quota=Quota(':memory:')); client=build_client(cfg,rt)
    try:
        denied=attach_role(Message(uid=707)); await client.on_message(denied); denied.reply.assert_not_awaited()
        for i in range(2):
            wrong=attach_role(Message(uid=707,cid=808,roles=(606,))); await client.on_message(wrong)
            assert wrong.reply.await_count==(1 if i==0 else 0)
        hidden=attach_role(Message(uid=707,cid=809,roles=(606,),target_visible=False)); await client.on_message(hidden); hidden.reply.assert_not_awaited()
        assert not p.calls and rt.quota.counts(707)==(0,0)
    finally: await client.close()


@pytest.mark.asyncio
async def test_role_only_disabled_without_intent(config, monkeypatch):
    fake_discord(monkeypatch)
    cfg=replace(config,message_content_intent=False,cooldown_seconds=0)
    p=FakeProvider(); rt=Runtime(cfg,p,quota=Quota(':memory:')); client=build_client(cfg,rt)
    try:
        m=attach_role(Message()); await client.on_message(m); m.reply.assert_not_awaited()
        await client.on_message(Message()); assert len(p.calls)==1
    finally: await client.close()
