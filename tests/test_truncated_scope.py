from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import json
import pytest
from botmenagerie.routing import quote_payload
from test_video_routing import (PAGE, OPTIONS, Message, reference, service, selection, answer, build_client,
                                fake_discord, runtime, LinkResult, check_route)
@pytest.mark.parametrize('cut', [1000, 2000])
@pytest.mark.parametrize('case', ['human','self','bot','webhook','system','other_channel','other_guild','hidden','no_history','disabled'])
async def test_reference_scope(cut,case,config_factory,monkeypatch):
    end = f'[甲]({PAGE})與[延伸 閱讀](https://example.net/'
    text = '文' * (cut - len(end) - 1) + ' ' + end + 'news) 文章說明'
    if cut == 1000:
        text += ' "a",' * 198
        assert len(text) == 2000
    fake_discord(monkeypatch)
    msg=Message(content='<@999> 請讀第一篇')
    target=reference(msg,text=text)
    if case=='self': target.author.id=msg.author.id
    if case=='bot': target.author.bot=True
    if case=='webhook': target.webhook_id=42
    if case=='system': target.is_system=lambda: True
    if case=='other_channel': msg.reference.channel_id=505
    if case=='other_guild': msg.reference.guild_id=606
    if case=='hidden': target.flags=NS(ephemeral=True)
    if case=='no_history': msg.channel.permissions_for=lambda user: NS(view_channel=True,send_messages=True,read_message_history=False)
    payload=json.loads(quote_payload(msg,target))
    assert payload['truncated'] and len(payload['text'])==cut and payload['text'].endswith(end)
    eligible=case in ('human','self')
    denied=case in ('other_channel','other_guild','hidden','no_history')
    settings=OPTIONS|dict(reply_context_enabled=case!='disabled',url_read_max_links=8)
    rt,calls=service(config_factory,stream=[selection(),answer()] if eligible else [answer()],**settings)
    bot=build_client(rt.cfg,rt)
    reader=AsyncMock(return_value=(LinkResult('example.org','text','Article'),))
    selector=AsyncMock(wraps=rt.provider.complete_links)
    upload=AsyncMock(wraps=rt.provider._upload)
    monkeypatch.setattr(runtime,'read_public_links',reader)
    monkeypatch.setattr(rt.provider,'complete_links',selector)
    monkeypatch.setattr(rt.provider,'_upload',upload)
    try:
        await bot.on_message(msg)
        msg.channel.fetch_message.assert_not_called()
        target.attachments[0].read.assert_not_called()
        upload.assert_not_called()
        if eligible:
            reader.assert_awaited_once_with((PAGE,))
            selector.assert_awaited_once()
            assert len(calls)==2 and 'https://' not in str(calls) and not rt.history.items
            assert rt.quota.counts(303)==(1,1)
        elif denied:
            check_route(rt,calls,(reader,selector),None)
        else:
            reader.assert_not_called()
            selector.assert_not_called()
            assert len(calls)==1 and calls[0][0]=='completions'
            if case=='disabled': assert 'example.org' not in str(calls)
        assert not rt._active
    finally:
        await bot.close()
