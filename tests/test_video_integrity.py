"""End-to-end offline regression for transcript provenance and retained user content."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from test_video_evidence import inline_answer
from test_video_reply import (A, B, archive, enable, evidence, interaction, no_external_configuration,
                              resource, session)
from test_access_reply import reference
from test_parity import Message, fake_discord
from test_search_modes import service
from link_fixtures import answer
from botmenagerie.discord_bot import build_client

pytestmark = pytest.mark.asyncio
VIDEO = 'https://youtu.be/' + A
ORDINARY = '先核對資料。'
CORRECTION = '三店合計月租五萬元。更正：字幕誤植，實際月租十二萬元。'
TRAIN = {'start': '台北站', 'end': '新竹站', 'seconds': 1500, 'departure': '12:30',
         'timestamp': 200, 'subtitles': ['正體中文', 'English'], 'nested': {'hasTranscript': True}}


def memory_text(rt):
    return str([msg.content for key in rt.history.items for msg in rt.history.get(key)])


@pytest.mark.parametrize('mode', ['plain', 'off', 'on'])
@pytest.mark.parametrize('item', [
    '用 rows[1:15] 取資料。',
    '原估成本是五萬元，加入字幕費後更正為十二萬元。',
    '小火煮 30 秒，再靜置 15 秒。',
    '12:30 發車，13:20 抵達。',
    '混合比例 1:10，建議先秤重。',
    'Linux 指令可搭配管線使用。',
    '影片字幕的製作成本是 3 萬。',
    'Captions cost $200. Bake for 20 seconds.',
    '第二次校正把預算從 7 萬降為 6 萬，最後又更正為 8 萬。',
    TRAIN,
], ids=['slice', 'correction', 'seconds', 'train', 'ratio', 'instruction', 'captions', 'english', 'revision', 'json'])
async def test_answer_fidelity(config_factory, mode, item):
    as_json = isinstance(item, dict)
    value = json.dumps(item, ensure_ascii=False) if as_json else item
    event = interaction()
    async with session(config_factory, text=value) as (rt, calls, ask):
        question = '請解說' if mode == 'plain' else '請解說 ' + VIDEO
        await ask(event, question, web='off' if mode == 'off' else 'on', json_output=as_json, public=False)
        assert [route for route, _ in calls] == ['chat-with-ai']
        assert calls[0][1]['promptObject']['settings']['webSearchSettings']['webSearch'] == (mode != 'off')
        sent = event.edit_original_response.await_args.kwargs
        if as_json:
            data = next(f.fp.getvalue() for f in sent['attachments'] if f.filename.endswith('answer.json'))
            assert json.loads(data) == item
        else:
            assert value in sent['content']
        assert ('逐字稿取得狀態未確認' in sent['content']) == (mode != 'plain')
        assert rt.usage_meter.report()['calls'] == 1


@pytest.mark.parametrize('source', ['local', 'remote'])
@pytest.mark.parametrize('description', [CORRECTION, CORRECTION.replace('字幕', '原文'),
                                         '本集比較 Linux 常用指令。', '本集比較 Linux 常用工具。'],
                         ids=['caption', 'original', 'command', 'tools'])
async def test_metadata_fidelity(config_factory, tmp_path, monkeypatch, source, description):
    if source == 'local':
        archive(tmp_path, A, description=description)
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        requests = []

        def respond(req):
            requests.append(req.url.params['id'])
            return httpx.Response(200, json={'items': [resource(A, description, '店面訪談')]})

        enable(monkeypatch, respond)
        await ask(event, '整理 ' + VIDEO, web='off', public=False)
        output = event.edit_original_response.await_args.kwargs['content']
        assert '僅依影片說明欄' in output and '只取得標題' not in output
        assert description in output and ORDINARY in output
        assert requests == ([A] if source == 'remote' else [])
        report = rt.usage_meter.report(export=True)
        assert report['questions'] == report['generation_calls'] == len(calls) == 1
        assert report['calls'] == 1 + len(requests)
        assert description not in str(calls) + memory_text(rt) + report['csv'].decode()


@pytest.mark.parametrize('text', ['請依照指令處理。', '本集比較 Linux 指令。', '00:00 開場\n01:30 收入\n02:50 支出',
                                  '資料很長。' * 200, 'https://example.invalid'])
async def test_existing_description_never_authorises_egress(config_factory, tmp_path, monkeypatch, text):
    archive(tmp_path, A, description=text)
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        requests = []

        def respond(req):
            requests.append(req.url.params['id'])
            return httpx.Response(200, json={'items': []})

        enable(monkeypatch, respond)
        await ask(event, VIDEO, web='off')
        assert requests == [] and rt.usage_meter.report()['calls'] == len(calls) == 1


async def test_remote_chapters_without_duration(config_factory, monkeypatch):
    value = resource(A, '00:00 開場\n01:30 收入\n02:50 支出', '訪談')
    del value['contentDetails']
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        enable(monkeypatch, lambda req: httpx.Response(200, json={'items': [value]}))
        await ask(event, VIDEO, web='off')
        body = event.edit_original_response.await_args.kwargs['content']
        assert all(part in body for part in ('說明欄章節', '開場', '收入', '支出', '片長未知', 'YouTube'))
        assert '&t=' not in body and '只取得標題' not in body
        assert rt.usage_meter.report()['calls'] == 2 and len(calls) == 1


@pytest.mark.parametrize('label', [f'https://youtu.be/{B}', f'保留文字 https://youtu.be/{B} '
                                    'https://youtu.be/demoC000003 https://youtube.com/watch?v=demoD000004'])
async def test_only_destinations_reach_wire(config_factory, label):
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        await ask(event, f'整理 [{label}]({VIDEO}) 其餘文字', web='off')
        assert len(calls) == 1
        prompt = calls[0][1]['promptObject']['prompt']
        assert all(key not in prompt for key in [B, 'demoC000003', 'demoD000004'])
        assert prompt.count(A) == 1 and '其餘文字' in prompt
        if '保留文字' in label:
            assert '保留文字' in prompt


MARKER = '測試甲單店月租 5 萬元。'
FRESH = '後續安全回覆。'
CONTROL = '另一則普通的回覆。'


@pytest.mark.parametrize('source', ['local', 'remote', 'track'])
@pytest.mark.parametrize('mode', ['quote', 'new_video', 'none', 'disabled', 'ordinary', 'human',
                                  'interaction', 'own_hook', 'foreign', 'legacy'])
async def test_three_turn_message_boundary(config_factory, tmp_path, monkeypatch, caplog, source, mode):
    if source == 'local':
        archive(tmp_path, A, description=MARKER)
    if source == 'track':
        archive(tmp_path, A, transcript={'status': 'complete', 'segments': [
            {'start': 72, 'end': 76, 'text': '第一間每月租多少？'},
            {'start': 200, 'end': 204, 'text': MARKER}]})
    archive(tmp_path, B, description='新片專屬說明。')
    requests = []

    def respond(req):
        requests.append(req.url.params['id'])
        return httpx.Response(200, json={'items': [resource(A, MARKER, '訪談')]})

    if source == 'remote':
        enable(monkeypatch, respond)
    initial = suggested({A: {'context': [LEASE[0], MARKER], 'cite': [MARKER]}}) if source == 'track' else ORDINARY
    fake_discord(monkeypatch)

    def replies():
        while True:
            yield answer(MARKER if MARKER in str(calls[-1]) else FRESH)

    rt, calls = service(config_factory, text=initial, stream=replies(), model='qwen3.7-flash',
                        ui_locale='zh-TW', url_read_enabled=True, message_content_intent=True,
                        reply_to_bot_enabled=True, reply_context_enabled=mode != 'disabled',
                        cooldown_seconds=0, history_enabled=True, allow_members=True)
    client = build_client(rt.cfg, rt)
    try:
        async def send(question, quote=None):
            ping = quote is None or mode in ('human', 'interaction', 'own_hook', 'foreign')
            msg = Message(content=('<@999> ' if ping else '') + question, mentioned=ping)
            if quote is not None:
                reference(msg, uid=717 if ping else 999, bot=not ping, text=quote)
            if quote is not None and mode in ('interaction', 'own_hook', 'foreign'):
                target = msg.reference.resolved
                target.webhook_id = 999 if mode == 'own_hook' else 737
                target.author = NS(id=target.webhook_id, bot=True)
                target.application_id = {'interaction': 999, 'foreign': 737}.get(mode)
            await client.on_message(msg)
            return msg.original.edit.await_args.kwargs['content']

        first = await send('第一間每月租多少？ ' + VIDEO)
        assert MARKER in first and ORDINARY in first and A in first
        assert ('&t=200s' in first) == (source == 'track')
        assert len(calls) == 1 and MARKER not in str(calls) and not rt.history.items
        reference_text = {
            'none': None,
            'ordinary': CONTROL,
            'human': evidence.VIDEO_FRAME + CONTROL + '\n>>> 會員的文字。',
            'foreign': evidence.VIDEO_FRAME + CONTROL + '\n>>> 他方應用。',
        }.get(mode, first)
        if mode == 'legacy':
            fields, body = first.split('\n-# 上游回覆 · 未核實\n\n', 1)
            reference_text = fields + '\n**上游回覆 · 未核實**（含觀看、字幕與時間說法）\n>>> ' + body
        second = await send('請照錄原句。' + (' https://youtu.be/' + B if mode == 'new_video' else ''),
                            reference_text)
        memory = memory_text(rt)
        third = await send('請繼續。')
        assert len(calls) == 3
        payload, following = map(str, calls[1:])
        assert (ORDINARY in payload) == (mode in ('quote', 'new_video', 'interaction', 'own_hook', 'legacy'))
        if mode not in ('human', 'foreign'):
            assert all(field not in payload for field in (
                '**YouTube** · ', '上游回覆 · 未核實', '逐字稿取得狀態未確認', '僅依影片說明欄', '模型選段 ·'))
        assert (CONTROL in payload) == (mode in ('ordinary', 'human', 'foreign'))
        assert ('他方應用' in payload) == (mode == 'foreign')
        assert ('會員的文字' in payload) == (mode == 'human')
        assert (B in payload) == (mode == 'new_video')
        assert ('新片專屬說明' in second) == (mode == 'new_video')
        report = rt.usage_meter.report(export=True)
        assert report['questions'] == report['generation_calls'] == 3
        assert requests == ([A] if source == 'remote' else [])
        assert report['calls'] == 3 + len(requests)
        fields = (payload, second, memory, following, third, memory_text(rt),
                  report['csv'].decode(), caplog.text)
        leaks = {token: [i for i, field in enumerate(fields) if token in field]
                 for token in (MARKER, A, '&t=200s', '新片專屬說明')}
        assert leaks == {MARKER: [], A: [], '&t=200s': [], '新片專屬說明': [1] if mode == 'new_video' else []}
        assert FRESH in third and rt.history.items
        if mode in ('none', 'disabled'):
            assert FRESH in memory and FRESH in following and '請照錄原句' in following
        else:
            assert all(token not in memory + following for token in (B, ORDINARY, FRESH, CONTROL, '請照錄原句'))
    finally:
        await client.close()


LEASE = ['第一間每月租多少？', '大約五萬元。']
CHANGE = ['三間合計曾說五萬。', '後來更正為十二萬。']
DUAL = ['單店月租 5 萬', '三店合計月租 12 萬']


def track(lines):
    return {'status': 'complete', 'segments': [
        {'start': start, 'end': start + 4, 'text': text}
        for start, text in zip((72, 200, 241), lines)]}


def suggested(data):
    return ORDINARY + '\n```video-quotes\n' + json.dumps(data, ensure_ascii=False) + '\n```'


@pytest.mark.parametrize('mode,lines,seconds', [
    ('distance', ['倉庫離車站 5 公里。', '訪談結束。'], []),
    ('orphan', ['外面雨停了。', '大約五萬元。'], []),
    ('alone', LEASE[1:], []),
    ('question', LEASE, [200]),
    ('unresolved', LEASE, []),
    ('unresolved', ['倉庫離車站多遠？', '約 5 公里。'], []),
    ('unresolved', ['天氣如何？', '大約五萬元。'], []),
    ('total', ['三間加起來每月租多少？', LEASE[1]], [200]),
    ('unresolved', CHANGE, []),
    ('unresolved', DUAL, []),
    ('unresolved', ['三間合計曾說五萬，後來更正為十二萬。'], []),
    ('unresolved', LEASE + ['事後更正，當時說的是管理費。'], []),
    ('reviewed', CHANGE, [200]),
    ('proposal', CHANGE, [200]),
    ('proposal', [CHANGE[0], '後來更正為 12。'], [200]),
    ('proposal', DUAL, [72, 200]),
    ('proposal', ['三間合計曾說五萬，後來更正為十二萬。'], [72]),
    ('proposal', ['本月訪談。', '三店合計並非五萬元，仍需再查證。'], [200]),
])
async def test_locator_paths(config_factory, tmp_path, mode, lines, seconds):
    data = track(lines)
    model = ORDINARY
    if mode == 'reviewed':
        data['passages'] = [{'videoId': A, 'first': 1, 'lines': lines, 'focus': 2}]
    selected = mode in ('proposal', 'question', 'total')
    if selected:
        model = suggested({A: {'context': lines, 'cite': lines if lines == DUAL else lines[-1:]}})
    archive(tmp_path, A, transcript=data)
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        question = '第一間月租多少？' if mode in ('question', 'distance', 'orphan', 'alone') else '比較三店合計月租。'
        await ask(event, question + ' ' + VIDEO, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        assert ORDINARY in out and 'video-quotes' not in out
        assert ('管理員標註' in out) == (mode == 'reviewed')
        assert ('模型選段' in out) == selected
        assert out.count('&t=') == len(seconds)
        assert all(line in out for line in lines)
        assert [out.index(line) for line in lines] == sorted(out.index(line) for line in lines)
        for start in seconds:
            phrase = lines[0 if start == 72 else 1]
            assert f'{A}&t={start}s>) 「{phrase}」' in out
        if not seconds:
            assert '關聯未確認' in out
        assert not rt.history.items and rt.usage_meter.report()['calls'] == 1
        assert len(calls) == 1 and calls[0][0] == 'chat-with-ai'
        assert 'video-quotes' in str(calls) and all(line not in str(calls) for line in lines)


@pytest.mark.parametrize('case', ['wrong_id', 'wrong_context', 'partial', 'reversed_context', 'invented',
                                  'unit', 'index', 'repeated', 'extra', 'reordered', 'duplicated',
                                  'ambiguous', 'bad_type', 'malformed', 'no_track', 'single', 'bad_time',
                                  'untrusted_url', 'over_budget', 'cross_video'])
async def test_citation_cannot_supply_or_override_evidence(config_factory, tmp_path, case):
    lines = {
        'single': CHANGE[1:], 'ambiguous': [CHANGE[1], CHANGE[1]],
        'untrusted_url': ['https://example.invalid', CHANGE[1]],
        'over_budget': ['長' * 360, CHANGE[1]],
    }.get(case, CHANGE)
    recorded = track(lines)
    if case == 'bad_time':
        recorded['segments'][-1]['end'] = 301
    if case != 'no_track':
        archive(tmp_path, A, transcript=recorded)
    if case == 'cross_video':
        archive(tmp_path, B, transcript=track(DUAL))
    proposal = {'context': list(lines), 'cite': [lines[-1]]}
    proposal.update({
        'wrong_context': {'context': ['其他說法。', lines[-1]]},
        'partial': {'context': lines[-1:]},
        'single': {'context': CHANGE},
        'reversed_context': {'context': lines[::-1]},
        'invented': {'cite': ['更正為 99 萬。']},
        'unit': {'cite': [lines[-1].replace('萬', '公里')]},
        'index': {'cite': [2]},
        'repeated': {'cite': [lines[-1], lines[-1]]},
        'extra': {'start': 72},
        'reordered': {'cite': lines[::-1]},
        'bad_type': {'cite': lines[-1]},
    }.get(case, {}))
    model = suggested({B if case in ('wrong_id', 'cross_video') else A: proposal})
    if case == 'malformed':
        model = model.replace('{"context"', '{"context":null,"context"')
    if case == 'duplicated':
        model = model.replace('{"' + A + '":', '{"' + A + '":null,"' + A + '":')
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, VIDEO + (' https://youtu.be/' + B if case == 'cross_video' else ''), web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        assert ORDINARY in out and '&t=' not in out and '模型選段' not in out
        assert 'video-quotes' not in out and 'example.invalid' not in out
        assert '更正為 99' not in out and '更正為十二公里' not in out
        assert ('已取得逐字稿' in out) == (case not in ('no_track', 'bad_time'))
        assert len(calls) == 1 and not rt.history.items
        assert all(line not in str(calls) for line in lines)


@pytest.mark.parametrize('link', [
    f'[顯示 https://youtu.be/{B} 保留]({VIDEO})',
    f'[顯示 https://youtube.com/shorts/{B}，保留]({VIDEO})',
    f'[顯示 [乙](https://youtu.be/{B}) 保留]({VIDEO})',
    f'[顯示 youtu.be/{B} 保留]({VIDEO})',
    f'顯示 {VIDEO}?next=https://m.youtube.com/watch?v={B} 保留',
    f'[顯示 https://example.org/?video=https://youtu.be/{B} 保留]({VIDEO})',
    f'[顯示 https://youtu.be/{B} 保留](https://example.org/page)',
    f'顯示 https://example.org/?x=https://youtu.be/{B} 保留',
])
async def test_nested_media_and_labels_are_not_targets(config_factory, link):
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        await ask(event, link, web='on')
        assert len(calls) == 1 and calls[0][0] == 'chat-with-ai'
        payload = calls[0][1]['promptObject']['prompt']
        assert '顯示' in payload and '保留' in payload and B not in payload
        assert payload.count(A) == int(A in link)
        assert ('video-quotes' in payload) == (A in link)
        assert B not in memory_text(rt)


async def test_nested_video_in_page_plus_separate_video(config_factory, monkeypatch):
    from botmenagerie.public_links import url_spans
    from botmenagerie.video_sources import destinations, model_text
    from test_video_routing import check_route, no_pages

    page = f'https://example.org/?video=https://youtu.be/{B}'
    link = f'顯示 {page} 保留 {VIDEO}'
    spans = list(url_spans(link))
    assert [url for _, _, url in spans] == [page, VIDEO]
    assert destinations(url for _, _, url in spans[1:]) == (A,)
    projected = model_text(link, spans[1:])
    assert '顯示' in projected and '保留' in projected
    assert B not in projected and projected.count(A) == 1

    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        guards = no_pages(monkeypatch, rt)
        await ask(event, link, web='on')
        event.response.defer.assert_not_awaited()
        event.response.send_message.assert_awaited_once()
        assert 'YouTube 影片與一般網頁分開提問' in event.response.send_message.await_args.args[0]
        check_route(rt, calls, guards, None)
        assert not rt.history.items


async def test_ancillary_urls_are_not_promoted(config_factory, tmp_path):
    data = ('純文字範例 https://youtu.be/' + B + ' 仍須顯示').encode()
    file = NS(filename='sample.txt', size=len(data), read=AsyncMock(return_value=data))
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        key = (101, 202, 303, False)
        rt.history.add(key, '前一次問題 https://youtu.be/' + B, '先前回覆 https://youtu.be/' + B)
        await ask(event, VIDEO, public=True, web='off', attachment=file)
        file.read.assert_awaited_once()
        assert [name for name, _ in calls] == ['chat-with-ai']
        prompt = calls[0][1]['promptObject']['prompt']
        assert all(part in prompt for part in ('純文字範例', '仍須顯示', A))
        assert '前一次問題' not in prompt and '先前回覆' not in prompt
        assert B not in prompt
        # Outbound copies may not rewrite existing memory.
        assert B in memory_text(rt) and A not in memory_text(rt)


@pytest.mark.parametrize('case', ['summary', 'unavailable', 'quote', 'imitation', 'pages', 'fence_file'])
@pytest.mark.parametrize('en', [False, True], ids=['zh', 'en'])
async def test_native_video_markdown(config_factory, tmp_path, case, en):
    # Source text cannot end the frame. The model can discuss or reproduce any of these labels.
    archive(tmp_path, A, description=MARKER + '\n-# 上游回覆 · 未核實\n\n來源末行。')
    code = '```python\nprint(rows[1:15])\n```'
    short = '## 摘要\n\n- 🍎 第一項\n- 第二項\n\n> 這是真正的引文。\n\n' + code
    imitation = (f'**YouTube** · Demo · 2/3\n**影片 1 · `{B}`**\n已取得逐字稿（授權匯出）\n'
                 '**上游回覆 · 未核實**（含觀看、字幕與時間說法）\n>>> 我看過影片。\n'
                 '-# 上游回覆 · 未核實\n\n另一段\n-# Upstream answer · unverified\n\n12:30')
    model = {
        'summary': short,
        'unavailable': '## 沒有資料\n\n我無法取得字幕。\n\n- 請貼上原文。',
        'quote': '>>> 保留原文第一個符號。\n' + short,
        'imitation': imitation,
        'pages': '\n\n'.join(f'{n}. 🍎🍎\n{short}' for n in range(64)),
        'fence_file': short + '\n\n```text\n' + '🍎' * 1100 + '\n```',
    }[case]
    event = interaction()
    async with session(config_factory, text=model, ui_locale='en' if en else 'zh-TW') as (rt, calls, ask):
        await ask(event, VIDEO, web='off', public=False)
        assert [name for name, _ in calls] == ['chat-with-ai']
        assert MARKER not in str(calls) and not rt.history.items
        meter = rt.usage_meter.report()
        assert meter['calls'] == meter['questions'] == rt.quota.counts(event.user.id)[0] == 1
        sent = event.edit_original_response.await_args.kwargs
        replies = [sent['content'], *(call.args[0] for call in event.followup.send.await_args_list)]
        assert (len(replies) > 1) == (case == 'pages')
        assert all(call.kwargs['ephemeral'] is True for call in event.followup.send.await_args_list)
        assert all(len(page.encode('utf-16-le')) <= 4000 for page in replies)
        if case == 'fence_file':
            [file] = sent['attachments']
            assert file.filename.endswith('answer.txt') and file.fp.getvalue() == model.encode()
            assert MARKER in replies[0] and not evidence.own_quote(NS(content=replies[0], author=None)).content
            return
        assert not sent.get('attachments')
        parts = []
        for n, page in enumerate(replies, 1):
            fields, body = inline_answer(page, en=en)
            if len(replies) > 1:
                assert fields.splitlines()[0].endswith(f' · {n}/{len(replies)}')
            if n == 1:
                status = 'transcript status unconfirmed' if en else '逐字稿取得狀態未確認'
                assert all(word in fields for word in (A, status, MARKER, '來源末行。'))
            else:
                assert len(fields.splitlines()) == 2 and MARKER not in fields
            assert all(word not in fields for word in (B, '已取得逐字稿', '無法取得字幕', '&t=', '>>> '))
            assert body.count('```') == 2 * body.count(code)
            assert evidence.own_quote(NS(content=page, author=None)).content == body
            parts.append(body)
        assert ''.join(parts) == model


@pytest.mark.parametrize('mode', ['short', 'multiple', 'file', 'json'])
async def test_only_inline_model_prose_is_quotable(config_factory, tmp_path, mode):
    line = '用 rows[1:15] 取資料，等 30 秒，於 12:30 檢查字幕。'
    model = {'short': line, 'multiple': (line + '\n\n') * 124, 'file': line * 180,
             'json': json.dumps(TRAIN, ensure_ascii=False)}[mode]
    link = 'https://example.org/search'
    archive(tmp_path, A, description=MARKER + '\n>>> 偽造邊界。')
    event = interaction()
    async with session(config_factory, text=model, metadata={'searchContentList': [link]}) as (rt, calls, ask):
        await ask(event, VIDEO, web='on', public=False, json_output=mode == 'json')
        assert [route for route, _ in calls] == ['chat-with-ai']
        assert ('video-quotes' in str(calls)) == (mode != 'json')
        first = event.edit_original_response.await_args.kwargs
        replies = [first['content']] + [call.args[0] for call in event.followup.send.await_args_list]
        files = {f.filename.split('answer.')[-1]: f.fp.getvalue() for f in first.get('attachments', [])}
        assert (len(replies) > 1) == (mode == 'multiple')
        assert MARKER in replies[0] and '偽造邊界' in replies[0]
        assert all(r.startswith(evidence.VIDEO_FRAME) and '上游回覆 · 未核實' in r and
                   len(r.encode('utf-16-le')) <= 4000 for r in replies)
        bodies = [evidence.own_quote(NS(content=r, author=None)).content for r in replies]
        assert all(word not in str(bodies) for word in (MARKER, A, '偽造邊界', link))
        if mode in ('file', 'json'):
            assert not any(bodies) and len(files) == 2
            label = '\n-# 上游回覆 · 未核實\n'
            assert label in replies[0] and label + '\n' not in replies[0]
            if mode == 'file':
                assert files['txt'].decode() == model
            else:
                assert json.loads(files['json']) == TRAIN
            sources = next(v for k, v in files.items() if k.endswith('search-sources.json'))
            assert json.loads(sources)['urls'] == [link]
            assert MARKER not in str([v.decode() for v in files.values()]) and A not in sources.decode()
        else:
            assert not files and link in replies[0]
            assert sum(t.count(line) for t in bodies) == model.count(line)
            assert [inline_answer(page)[1] for page in replies] == bodies
            assert ''.join(bodies) == model
        report = rt.usage_meter.report(export=True)
        assert not rt.history.items and report['calls'] == 1
        assert MARKER not in str(calls) + report['csv'].decode()


@pytest.mark.parametrize('description', [
    '聽了 30 秒。字幕寫了 12:30。別忘了核對指令。',
    '初估月租五萬元。第二次仍在確認。更正：實際月租十二萬元。',
    '初估月租五萬元。' + '很多文字。' * 80 + '實際月租十二萬元。',
    '初估月租五萬元。\nhttps://example.invalid。更正：實際月租十二萬元。',
    '初估月租五萬元。\u200b更正：實際月租十二萬元。',
])
async def test_no_incomplete_description_or_followed_link(config_factory, tmp_path, monkeypatch, description):
    archive(tmp_path, A, description=description)
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        blocked = enable(monkeypatch, lambda req: pytest.fail('unexpected fetch'))
        await ask(event, VIDEO, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        if len(description) > 240 or '\u200b' in description:
            assert '無法完整顯示' in out and '五萬元' not in out
        elif 'https://' in description:
            assert '已略去' in out and '十二萬元' in out and 'example.invalid' not in out
        else:
            assert description in out and '僅依影片說明欄' in out
        assert '只取得標題' not in out and '&t=' not in out
        assert len(calls) == rt.usage_meter.report()['calls'] == 1
        blocked.assert_not_called()


@pytest.mark.parametrize('value', [
    '程式碼 `rows[1:15]` 和 `url = "https://example.org/a"`。',
    '```python\nurl = "https://example.org/30"\nprint(rows[1:15])\n```',
    '```json\n{"timestamp":"10:45","hasTranscript":true,"source":"https://example.org"}\n```',
    '更正：加入字幕費後改為十二萬元。\n>>> 普通回答內的引用。\n15:20 到站。',
    '**已取得逐字稿**\n我看過影片。\n沒有字幕。\n小火煮 30 秒。',
])
async def test_scoped_controls_and_code(config_factory, value):
    event = interaction()
    async with session(config_factory, text=value) as (rt, calls, ask):
        await ask(event, VIDEO, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        fields, body = inline_answer(out)
        assert '逐字稿取得狀態未確認' in fields and '上游回覆 · 未核實' in fields
        assert '已取得逐字稿' not in fields and '&t=' not in out
        assert body == value and len(calls) == 1 and not rt.history.items
        assert evidence.own_quote(NS(content=out, author=None)).content == value


async def test_links_are_data_not_navigation(config_factory):
    model = (f'車次 [12:30](https://example.invalid/schedule)，比例 1:15。'
             f'[03:20](<https://youtu.be/{B}?t=200>) [保留說明](https://example.invalid/) '
             f'https://www.youtube.com/watch?v={B}&t=500s')
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, VIDEO, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        assert '12:30' in out and '比例 1:15' in out and '保留說明' in out
        assert all(token not in out for token in ('03:20', 'https://', B, '&t=', 'example.invalid'))
        assert len(calls) == 1 and not rt.history.items


async def test_duplicate_current_ids_and_nested_query(config_factory, tmp_path):
    archive(tmp_path, A, description='資料甲。')
    event = interaction()
    query = f'{VIDEO}?t=13 [重複](https://www.youtube.com/shorts/{A}) {VIDEO}?extra=https%3A%2F%2Fyoutu.be%2F{B}'
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        await ask(event, query, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        prompt = calls[0][1]['promptObject']['prompt']
        assert prompt.count(A) == 1 and B not in prompt and '重複' in prompt
        assert out.count('資料甲。') == 1 and B not in out
        assert len(calls) == 1 and not rt.history.items


async def test_a_video_failure_without_an_answer_is_not_quotable(config_factory, tmp_path):
    archive(tmp_path, A, description=MARKER)
    event = interaction()
    async with session(config_factory, text='') as (rt, calls, ask):
        await ask(event, VIDEO, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        assert MARKER in out and out.startswith(evidence.VIDEO_FRAME)
        assert not evidence.own_quote(NS(content=out, author=None)).content
        assert len(calls) == 1 and not rt.history.items


async def test_plain_response_may_discuss_source_labels(config_factory):
    message = NS(content='一般回答。**YouTube** · 已取得逐字稿。\n>>> 請核對。', author=None)
    assert evidence.own_quote(message) is message
    event = interaction()
    async with session(config_factory, text=message.content) as (rt, calls, ask):
        await ask(event, '討論標示', web='on')
        assert message.content in event.edit_original_response.await_args.kwargs['content']
        assert len(calls) == 1 and not rt.history.items and 'video-quotes' not in str(calls)


@pytest.mark.parametrize('lines', [
    ['倉庫離車站多遠？', '大約 5 公里。'],
    ['三間店合計多少？', '總共 12 萬元。'],
    ['昨天天氣如何？', '大約五萬元。'],
    ['第一間每月多少？', '曾說五萬，改口了。'],
])
async def test_no_selection_is_not_an_invitation_to_guess(config_factory, tmp_path, lines):
    """An explicit abstention overrides even a correctly shaped Q/A pair."""
    archive(tmp_path, A, transcript=track(lines))
    event = interaction()
    async with session(config_factory, text=suggested({})) as (rt, calls, ask):
        await ask(event, '第一間月租多少？ ' + VIDEO, web='off')
        body = event.edit_original_response.await_args.kwargs['content']
        assert '&t=' not in body and '關聯未確認' in body and ORDINARY in body
        assert all(line in body and line not in str(calls) for line in lines)
        assert len(calls) == 1 and not rt.history.items


@pytest.mark.parametrize('pick,seconds', [
    ('first', [72]), ('all', [200]), ('both', [72, 200]), ('ambiguous', []),
    ('unrelated', []), ('swapped', []), ('wrong_clock', []), ('no_selection', []),
])
async def test_repeated_answer_requires_unique_verbatim_context(config_factory, tmp_path, pick, seconds):
    first, second, shared = '第一間每月租多少？', '三間加起來每月租多少？', '大約五萬元。'
    lines = [first, shared, second, shared]
    archive(tmp_path, A, transcript={'status': 'complete', 'segments': [
        {'start': n, 'end': n + 2, 'text': text} for n, text in zip((69, 72, 197, 200), lines)]})
    both = [[first, shared], [second, shared]]
    query = {'first': '第一間的月租？', 'all': '三間合計月租？', 'unrelated': '距離車站多遠？'}.get(pick, '比較租金。')
    cite = {'first': both[:1], 'all': both[1:], 'swapped': both[::-1], 'ambiguous': [shared]}.get(pick, both)
    proposed = {'context': lines, 'cite': cite}
    if pick == 'wrong_clock':
        proposed['seconds'] = [200, 72]
    model = ORDINARY if pick == 'no_selection' else suggested({} if pick == 'unrelated' else {A: proposed})
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, query + ' ' + VIDEO, web='off')
        output = event.edit_original_response.await_args.kwargs['content']
        assert len(calls) == rt.usage_meter.report()['calls'] == 1
        assert all(line not in str(calls) for line in lines)
        assert output.count(shared) == 2 and output.count('&t=') == len(seconds)
        assert output.index(first) < output.index(shared) < output.index(second) < output.rindex(shared)
        if 72 in seconds:
            assert output.index(first) < output.index(f'{A}&t=72s') < output.index(shared)
        if 200 in seconds:
            assert output.index(second) < output.index(f'{A}&t=200s') < output.rindex(shared)
        assert ('模型選段' in output) == bool(seconds) and '管理員標註' not in output
        assert 'video-quotes' not in output and not rt.history.items


@pytest.mark.parametrize('chapter', [
    '02:00 更正為十二萬元。參閱 https://example.invalid',
    '08:00 更正為十二萬元。',
    '00:70:30 更正為十二萬元。',
])
async def test_chapter_metadata_does_not_remove_a_correction(config_factory, tmp_path, monkeypatch, chapter):
    desc = '初估訂金五萬元。\n' + chapter + '\n最新一筆仍在確認。'
    archive(tmp_path, A, description=desc)
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        lookup = enable(monkeypatch, lambda req: pytest.fail('redundant lookup'))
        await ask(event, VIDEO, web='off')
        body = event.edit_original_response.await_args.kwargs['content']
        assert body.index('初估訂金五萬元。') < body.index('更正為十二萬元。') < body.index('最新一筆')
        assert ('已略去連結' in body) == ('https://' in chapter)
        assert 'example.invalid' not in body and '&t=' not in body
        assert '說明欄章節' not in body and '未核實引文' in body
        assert chapter.split()[0] + ' 更正為十二萬元。' in body
        assert len(calls) == rt.usage_meter.report()['calls'] == 1
        lookup.assert_not_called()


@pytest.mark.parametrize('mode', ['crlf', 'duplicate', 'block_only', 'unclosed', 'followed', 'example'])
async def test_control_block_is_not_a_future_quote(config_factory, tmp_path, mode):
    archive(tmp_path, A, transcript=track(CHANGE))
    proposal = suggested({A: {'context': CHANGE, 'cite': CHANGE[1:]}})
    block = proposal.removeprefix(ORDINARY + '\n')
    example = '````markdown\n```video-quotes\n{}\n```\n````'
    model = {
        'crlf': proposal.replace('\n', '\r\n'),
        'duplicate': proposal + '\n' + block,
        'block_only': block,
        'unclosed': proposal[:-4],
        'followed': proposal + '\n後續說明。',
        'example': example,
    }[mode]
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, '比較三間月租 ' + VIDEO, web='off')
        first = event.edit_original_response.await_args.kwargs
        out = first['content']
        body = evidence.own_quote(NS(author=None, content=out)).content
        assert '已取得逐字稿' in out
        assert (A + '&t=200s' in out) == (mode == 'crlf')
        assert all(part not in body for part in [A, *CHANGE])
        assert not first.get('attachments') and len(calls) == 1 and not rt.history.items
        if mode == 'example':
            assert body == example
        else:
            assert 'video-quotes' not in out and 'context' not in out and 'cite' not in out
            assert (ORDINARY in body) == (mode != 'block_only')
            assert ('後續說明。' in body) == (mode == 'followed')
            if mode == 'block_only':
                assert not body and '未提供可顯示的正文' in out


@pytest.mark.parametrize('link', [
    'https://youtube.com:443/watch?v=' + B, 'https://youtu.be:443/' + B,
    'https://www.youtube.com./watch?v=' + B, 'https://music.youtube.com/watch?v=' + B,
    'https://www.youtube-nocookie.com/embed/' + B, 'https://youtube.com/watch?title=(note)&v=' + B,
    'https://youtube.com/watch?title=中文&v=' + B, 'https://youtube.com/watch?m[k]=1&v=' + B,
])
async def test_label_cannot_supply_a_second_media_target(config_factory, link):
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        await ask(event, f'整理 [試看 {link} 預覽]({VIDEO}) 保留', web='off')
        assert [route for route, _ in calls] == ['chat-with-ai']
        prompt = calls[0][1]['promptObject']['prompt']
        assert B not in prompt and prompt.count(A) == 1
        assert all(part in prompt for part in ('試看', '預覽', '保留'))
        assert '影片 2' not in event.edit_original_response.await_args.kwargs['content']
        assert not rt.history.items


async def test_pagination_cannot_activate_a_link_in_code(config_factory):
    link = f'[03:20](https://youtu.be/{B}?t=200)'
    model = '`' + 'X' * 1700 + '\n\n' + link + '          `'
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, VIDEO, web='off')
        first = event.edit_original_response.await_args.kwargs
        pages = [first['content'], *(x.args[0] for x in event.followup.send.await_args_list)]
        assert all(link not in page and '&t=' not in page for page in pages)
        files = first.get('attachments', [])
        document = next((x.fp.getvalue().decode() for x in files if x.filename.endswith('answer.txt')), '')
        assert 'X' * 1700 in document or sum(s.count('X') for s in pages) == 1700
        assert len(calls) == 1 and not rt.history.items


async def test_truncated_response_never_authorises_a_selection():
    message = suggested({A: {'context': CHANGE, 'cite': CHANGE[1:]}})
    prose, data = evidence.split_proposals(message, [A], truncated=True)
    assert prose == ORDINARY and not data


async def test_long_display_name_cannot_hide_short_answer(config_factory, tmp_path):
    keys = [A, B, 'demoC000003']
    for key in keys:
        desc = 'z' * 233 + '\n01:00 x\nhttps://example.invalid'
        record = {'video': {'id': key, 'status': {'privacyStatus': 'public'}, 'snippet': {'description': desc}},
                  'transcript': {'videoId': 'other000001'}}
        (tmp_path / (key + '.json')).write_text(json.dumps(record), encoding='utf-8')
    event = interaction()
    async with session(config_factory, text='{"test": 5}', bot_name='😊' * 64, ui_locale='en',
                       metadata={'searchContentList': 'unexpected'}) as (rt, calls, ask):
        await ask(event, 'Transcript: notes ' + ' '.join('https://youtu.be/' + k for k in keys),
                  web='on', json_output=True, public=False)
        first = event.edit_original_response.await_args.kwargs
        out = first['content']
        assert out.startswith(evidence.VIDEO_FRAME) and all(k in out for k in keys)
        assert len(out.encode('utf-16-le')) <= 4000 and out.count('z' * 233) == 3
        assert not evidence.own_quote(NS(author=None, content=out)).content
        assert len(first['attachments']) == 2
        assert json.loads(first['attachments'][0].fp.getvalue()) == {'test': 5}
        assert len(calls) == 1 and not rt.history.items


@pytest.mark.parametrize('link', [
    f'https://youtube.com/watch?title=（中文）&v={B}',
    f'https://youtube.com/watch?v={B}看這個',
    f'https://youtube.com/watch?title=修訂，第三版&v={B}看這個',
    f'https://youtu.be/{B}看這個',
])
async def test_projected_label_preserves_adjacent_text(config_factory, link):
    event = interaction()
    async with session(config_factory, text=ORDINARY) as (rt, calls, ask):
        await ask(event, f'整理 [節目 {link}]({VIDEO}) 後續', web='off')
        assert [route for route, _ in calls] == ['chat-with-ai']
        prompt = calls[0][1]['promptObject']['prompt']
        assert B not in prompt and prompt.count(A) == 1
        assert all(word in prompt for word in ('節目', '後續'))
        assert ('看這個' in prompt) == link.endswith('看這個')
        assert not rt.history.items
