import json, pytest
from unittest.mock import AsyncMock
from botmenagerie.routing import quote_payload
from test_video_routing import (OPTIONS, VIDEO, PAGE, fake_discord, service,
    selection, answer, LinkResult, runtime, build_client, Message, reference, check_route)

@pytest.mark.parametrize('cut', [1000, 2000])
@pytest.mark.parametrize('gap', ['與', '，', ' '])
@pytest.mark.parametrize('label', ['乙', '延伸 閱讀'])
@pytest.mark.parametrize('ask,first', [
    ('請比較 ' + VIDEO, PAGE), ('請比較 ' + PAGE, VIDEO), ('請讀第一篇', PAGE)])
async def test_quote_prefix(config_factory, monkeypatch, cut, gap, label, ask, first):
    end = f'[甲]({first}){gap}[{label}](https://example.net/'
    text = '文' * (cut - 1 - len(end)) + ' ' + end + 'news) 文章說明'
    if cut == 1000:
        text += ' "a",' * 198
        assert len(text) == 2000
    fake_discord(monkeypatch)
    rt, calls = service(config_factory, stream=[selection(), answer()],
                        **(OPTIONS | dict(history_enabled=True, cooldown_seconds=60)))
    read = AsyncMock(return_value=(LinkResult('example.org', 'text', 'Article'),))
    monkeypatch.setattr(runtime, 'read_public_links', read)
    bot = build_client(rt.cfg, rt)
    try:
        msg = Message(content='<@999> ' + ask)
        reference(msg, text=text)
        data = json.loads(quote_payload(msg, msg.reference.resolved))
        assert data['truncated'] and len(data['text']) == cut and data['text'].endswith(end)
        await bot.on_message(msg)
        if ask == '請讀第一篇':
            read.assert_awaited_once_with((PAGE,))
            assert len(calls) == 2
        else:
            check_route(rt, calls, (read,), None)
            edit = msg.original.edit
            assert 'separately' in (edit.await_args.kwargs['content'] if edit.called else msg.reply.await_args.args[0])
    finally:
        await bot.close()
