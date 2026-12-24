"""Synthetic slash-command acceptance. No Discord login or external requests."""
import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from botmenagerie import video_evidence as evidence, video_sources as sources
from botmenagerie.discord_bot import build_client
from link_fixtures import answer
from test_parity import Message
from test_search_modes import service
from test_slash_visibility import group, interaction
from test_video_evidence import A, B, enable, inline_answer, resource


def archive(tmp_path, video_id, *, description='', transcript=None):
    video = {'id': video_id, 'status': {'privacyStatus': 'public'},
             'contentDetails': {'duration': 'PT5M'}, 'snippet': {'description': description}}
    record = {'video': video}
    if transcript is not None:
        record['transcript'] = dict(videoId=video_id, **transcript)
    (tmp_path / (video_id + '.json')).write_text(json.dumps(record), encoding='utf-8')


@asynccontextmanager
async def session(config_factory, *, text='保留分析。', metadata=None, repair=False, **settings):
    options = dict(model='qwen3.7-flash', ui_locale='zh-TW', url_read_enabled=True, cooldown_seconds=0,
                   allow_members=True, history_enabled=True, max_concurrent=2) | settings
    rt, calls = service(config_factory, stream=[answer('{"ok":true}')] if repair else [],
                        text=text, metadata=metadata, **options)
    client = build_client(rt.cfg, rt)
    try:
        yield rt, calls, group(client).get_command('ask').callback
    finally:
        await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('case', ['claims', 'denies', 'description', 'times', 'pair'])
async def test_verified_video_reply(config_factory, tmp_path, monkeypatch, case):
    question = f'比較租金 [甲](https://youtu.be/{A}?t=99)'
    model = '這段討論成本。'
    if case == 'claims':
        model += '我看過影片，已取得逐字稿。'
    if case == 'denies':
        model += '這支影片沒有字幕。'
    if case in ('times', 'pair'):
        lines = ['單店月租 5 萬', '三店合計月租 12 萬']
        block = json.dumps({A: {'context': lines, 'cite': lines}}, ensure_ascii=False)
        model += '\n```video-quotes\n' + block + '\n```'
        archive(tmp_path, A, transcript={'status': 'complete', 'segments': [
            {'start': 72, 'end': 78, 'text': '單店月租 5 萬'},
            {'start': 200, 'end': 208, 'text': '三店合計月租 12 萬'}]})
    if case == 'pair':
        question += f' https://www.youtube.com/watch?v={B}'
    if case in ('description', 'pair'):
        archive(tmp_path, B if case == 'pair' else A, description='本集介紹租金與人事成本。')
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, question, public=False)
        assert not rt.history.items
    assert [route for route, _ in calls] == ['chat-with-ai']
    result = event.edit_original_response.await_args.kwargs['content']
    fields, quoted = inline_answer(result)
    assert '上游回覆 · 未核實' in fields and quoted == model.split('\n```')[0]
    assert '這段討論成本' not in fields and '這段討論成本' in quoted and 'video-quotes' not in result
    if case in ('claims', 'denies', 'description', 'pair'):
        assert '逐字稿取得狀態未確認' in fields
        assert '沒有字幕' not in fields and '我看過' not in fields
        if case in ('claims', 'denies'):
            assert '已取得逐字稿' not in fields and '&t=' not in result
    if case in ('description', 'pair'):
        assert '僅依影片說明欄' in fields and '租金與人事成本' in fields
    if case in ('times', 'pair'):
        assert '已取得逐字稿' in fields and '模型選段' in fields
        assert fields.count('&t=') == 2 and '&t=' not in quoted
        for quote, second in [('單店月租 5 萬', 72), ('三店合計月租 12 萬', 200)]:
            assert any(quote in line and f'{A}&t={second}s' in line for line in fields.splitlines())
        assert '&t=99' not in result


@pytest.fixture(autouse=True)
def no_external_configuration(tmp_path, monkeypatch):
    monkeypatch.setenv('YOUTUBE_EVIDENCE_DIR', str(tmp_path))
    monkeypatch.delenv('YOUTUBE_PUBLIC_METADATA', raising=False)
    monkeypatch.delenv('YOUTUBE_DATA_API_KEY', raising=False)


@pytest.mark.asyncio
@pytest.mark.parametrize('case', ['switch', 'quota', 'mixed', 'too_many', 'context'])
async def test_refused_before_source_io(config_factory, monkeypatch, case):
    guard = AsyncMock(side_effect=AssertionError('Not admitted'))
    monkeypatch.setattr(evidence, 'local_source', guard)
    monkeypatch.setattr(evidence, 'public_sources', guard)
    options = dict(youtube_enabled=case != 'switch')
    if case == 'quota':
        options['user_daily_limit'] = 1
    if case == 'context':
        options['context_max_chars'] = 10
    async with session(config_factory, **options) as (rt, calls, ask):
        if case == 'quota':
            assert rt.quota.reserve(303, 1, 0)
        before = rt.quota.counts(303)
        event = interaction()
        question = ' '.join('https://youtu.be/' + k for k in (
            (A, B, 'demoC000003', 'demoD000004') if case == 'too_many' else (A,)))
        if case == 'mixed':
            question += ' https://example.invalid'
        await ask(event, question, public=False, read_links=case == 'mixed')
        if case == 'context':
            # The private acknowledgement precedes final prompt construction.
            event.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
            event.edit_original_response.assert_awaited_once()
        else:
            event.response.defer.assert_not_awaited()
            assert event.response.send_message.await_args.kwargs['ephemeral'] is True
        guard.assert_not_called()
        report = rt.usage_meter.report()
        assert not calls and not rt.history.items and not rt._last and not rt._active
        assert rt.quota.counts(303) == before and report['questions'] == report['calls'] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize('case', ['local', 'api'])
async def test_revocation_stops_next_operation(config_factory, monkeypatch, case):
    event = interaction()
    seen = []

    def revoke():
        event.channel.permissions_for = lambda member: NS(view_channel=False, send_messages=False)

    def handler(request):
        seen.append('api')
        revoke()
        return httpx.Response(200, json={'items': [resource(A, 'private sample')]})

    def local(directory, key):
        seen.append('file')
        if case == 'local':
            revoke()
        return sources.Source()

    async with session(config_factory) as (rt, calls, ask):
        enable(monkeypatch, handler)
        monkeypatch.setattr(sources, '_archive', local)
        await ask(event, f'https://youtu.be/{A} https://youtu.be/{B}')
        assert seen == (['file'] if case == 'local' else ['file', 'file', 'api'])
        assert len(calls) == 1 and not rt.history.items and not rt._active
        # An already completed Unified attempt remains in the meter.
        assert rt.usage_meter.report()['calls'] == 1
        event.edit_original_response.assert_not_awaited()
        event.followup.send.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['json', 'repair', 'long', 'chunks', 'search'])
async def test_visibility_files_and_search(config_factory, monkeypatch, tmp_path, mode):
    as_json = mode in ('json', 'repair')
    value = {'json': '{"ok":true}', 'repair': 'format me', 'long': '長文' * 3000,
             'chunks': '段落測試。\n\n' * 500}.get(mode, '成本分析。')
    metadata = {'searchContentList': ['https://example.org/search'], 'transcript': 'fake',
                'videoId': A, 'description': 'search material'}
    archive(tmp_path, A, description='租約與稅制。')
    event = interaction()
    async with session(config_factory, text=value, metadata=metadata, repair=mode == 'repair') as (rt, calls, ask):
        await ask(event, f'https://youtu.be/{A}', public=False, web='on', json_output=as_json)
        event.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        first = event.edit_original_response.await_args.kwargs
        assert '僅依影片說明欄' in first['content'] and '逐字稿取得狀態未確認' in first['content']
        assert 'search material' not in first['content'] and '已取得逐字稿' not in first['content']
        files = {f.filename: f.fp.getvalue() for f in first.get('attachments', [])}
        if as_json:
            assert set(files) == {'answer.json', 'search-sources.json'}
            assert json.loads(files['answer.json']) == {'ok': True}
            assert json.loads(files['search-sources.json'])['urls'] == ['https://example.org/search']
            assert b'videoId' not in files['search-sources.json']
        elif mode == 'long':
            assert files['answer.txt'].decode().startswith(value)
        elif mode == 'chunks':
            assert not files and event.followup.send.await_count
            for call in event.followup.send.await_args_list:
                assert call.kwargs['ephemeral'] is True
                assert len(call.args[0].encode('utf-16-le')) <= 4000
        else:
            assert '<https://example.org/search>' in first['content']
        assert [route for route, _ in calls] == ['chat-with-ai'] + ['completions'] * (mode == 'repair')
        report = rt.usage_meter.report(export=True)
        assert report['questions'] == 1 and report['calls'] == len(calls)
        assert not rt.history.items and '租約與稅制' not in str(calls)
        assert A not in report['csv'].decode() and '租約' not in report['csv'].decode()


@pytest.mark.asyncio
async def test_real_entry_batch_and_followup(config_factory, monkeypatch, caplog):
    seen = []

    def handler(request):
        seen.append(request.url.params['id'])
        return httpx.Response(200, json={'items': [resource(B, '第二間門市。'), resource(A, '第一間門市。')]})

    async with session(config_factory, text='五萬 [03:20](https://youtu.be/WRONG?t=200)。') as (rt, calls, ask):
        enable(monkeypatch, handler)
        event = interaction()
        question = (f'[https://youtu.be/demoC000003](https://youtu.be/{A}?t=777)'
                    f'與[乙](https://www.youtube.com/watch?v={B}) https://youtu.be/{A}')
        await ask(event, question, web='off')
        note = event.edit_original_response.await_args.kwargs['content']
        assert seen == [A + ',' + B]
        assert note.index(A) < note.index('第一間') < note.index(B) < note.index('第二間')
        assert 'WRONG' not in note and '03:20' not in note and '&t=' not in note
        assert not rt.history.items and len(calls) == 1
        assert calls[0][1]['promptObject']['settings']['webSearchSettings']['webSearch'] is False
        report = rt.usage_meter.report(export=True)
        assert (report['questions'], report['generation_calls'], report['calls']) == (1, 1, 2)
        assert all(value not in caplog.text + report['csv'].decode() for value in (
            A, B, 'offline-test-key', '第一間', '第二間'))
        await ask(interaction(), '一般提問', web='on')
        assert len(calls) == 2 and len(seen) == 1
        assert all(value not in str(calls[-1]) for value in (A, B, '第一間', '第二間'))
        assert not rt.history.items


@pytest.mark.asyncio
async def test_concurrent_slash_users(config_factory, tmp_path):
    archive(tmp_path, A, description='第一個來源。')
    archive(tmp_path, B, description='第二個來源。')
    async with session(config_factory) as (rt, calls, ask):
        first, second = interaction(), interaction(Message(uid=404))
        await asyncio.gather(ask(first, f'https://youtu.be/{A}'), ask(second, f'https://youtu.be/{B}'))
        left = first.edit_original_response.await_args.kwargs['content']
        right = second.edit_original_response.await_args.kwargs['content']
        assert '第一個來源' in left and B not in left and '第二個來源' not in left
        assert '第二個來源' in right and A not in right and '第一個來源' not in right
        assert len(calls) == 2 and not rt.history.items and not rt._active


@pytest.mark.asyncio
@pytest.mark.parametrize('failure', ['empty', 'missing', 'bad_detail', 'timeout', 'connection', 'nested', 'non_object'])
async def test_generation_failure_still_labels_each_video(config_factory, monkeypatch, tmp_path, failure):
    archive(tmp_path, B, description='第二支的公開說明。')
    event = interaction()
    async with session(config_factory) as (rt, _, ask):
        denied = enable(monkeypatch, lambda request: pytest.fail('Extra call after failure'))
        data = {'empty': {'aiRecord': {'status': 'SUCCESS', 'aiRecordDetail': {'resultObject': []}}},
                'missing': {}, 'bad_detail': {'aiRecord': {'status': 'SUCCESS', 'aiRecordDetail': ['bad']}}}
        post = AsyncMock(return_value=httpx.Response(200, json=data.get(failure, {})))
        if failure == 'timeout':
            post.side_effect = httpx.ReadTimeout('synthetic timeout')
        if failure == 'connection':
            post.side_effect = httpx.ConnectError('synthetic connection failure')
        if failure == 'nested':
            post.return_value = httpx.Response(200, content=b'[' * 2000 + b']' * 2000)
        if failure == 'non_object':
            post.return_value = httpx.Response(200, json=['test'])
        monkeypatch.setattr(rt.provider.extra.inner, 'post', post)
        await ask(event, f'https://youtu.be/{A} https://youtu.be/{B}', public=False, json_output=True)
        result = event.edit_original_response.await_args.kwargs
        assert not result.get('attachments') and result['content'].count('逐字稿取得狀態未確認') == 2
        assert '第二支的公開說明' in result['content'] and '已取得逐字稿' not in result['content']
        assert '上游回覆，' not in result['content']
        assert '-# 上游回覆' not in result['content']
        assert not evidence.own_quote(NS(content=result['content'], author=None)).content
        assert not rt.history.items and rt.usage_meter.report()['calls'] == 1
        denied.assert_not_called()
        post.assert_awaited_once()


@pytest.mark.asyncio
async def test_no_video_processing_on_normal_qa(config_factory, monkeypatch):
    guard = AsyncMock(side_effect=AssertionError('Not a video request'))
    monkeypatch.setattr(evidence, 'local_source', guard)
    monkeypatch.setattr(evidence, 'public_sources', guard)
    event = interaction()
    async with session(config_factory, text='字幕編輯從 01:12 開始。') as (rt, calls, ask):
        await ask(event, '如何編輯字幕？', web='on')
        result = event.edit_original_response.await_args.kwargs
        assert '字幕編輯從 01:12 開始。' in result['content'] and '逐字稿取得狀態' not in result['content']
        assert not rt.history.items and len(calls) == 1
        guard.assert_not_called()


@pytest.mark.asyncio
async def test_user_material_and_history_are_not_track_data(config_factory, monkeypatch):
    async with session(config_factory) as (rt, calls, ask):
        rt.history.add((101, 202, 303, True), 'https://youtu.be/' + B, '我有逐字稿。')
        local = AsyncMock(return_value=sources.Source())
        monkeypatch.setattr(evidence, 'local_source', local)
        event = interaction()
        await ask(event, f'https://youtu.be/{A}?start=72 逐字稿：03:20 三店合計 12 萬', public=False)
        local.assert_awaited_once_with(A)
        note = event.edit_original_response.await_args.kwargs['content']
        assert '使用者提供' in note and '逐字稿取得狀態未確認' in note
        assert B not in note and '&t=' not in note and '僅依影片說明欄' not in note
        assert len(calls) == 1 and A not in str(rt.history.items)


@pytest.mark.asyncio
async def test_permission_lost_after_first_video_message(config_factory, tmp_path):
    archive(tmp_path, A, description='門市規劃。')
    event = interaction()

    async def revoke(**kwargs):
        assert '門市規劃' in kwargs['content']
        event.channel.permissions_for = lambda member: NS(view_channel=False, send_messages=False)

    event.edit_original_response.side_effect = revoke
    async with session(config_factory, text='重點。\n\n' * 750) as (rt, calls, ask):
        await ask(event, 'https://youtu.be/' + A)
        event.edit_original_response.assert_awaited_once()
        event.followup.send.assert_not_called()
        assert not rt.history.items and len(calls) == 1


@pytest.mark.asyncio
async def test_maximum_video_note_remains_visible_with_json(config_factory, tmp_path):
    keys = [A, B, 'demoC000003']
    for key in keys:
        # JSON has no text selection block. Exercise the same six-link size
        # bound with two independently verified local selections per video.
        parts = [(71, '單店月租？'), (72, '單店月租 5 萬' + '🌰' * 30),
                 (199, '三店合計？'), (200, '三店合計 12 萬' + '🌰' * 30)]
        segments = [{'start': n, 'end': n + 1, 'text': line} for n, line in parts]
        passages = [{'videoId': key, 'first': i + 1, 'focus': i + 2,
                     'lines': [parts[i][1], parts[i + 1][1]]} for i in (0, 2)]
        archive(tmp_path, key, transcript={'status': 'partial', 'segments': segments, 'passages': passages})
    async with session(config_factory, text='{"ok":true}', ui_locale='en', bot_name='*' * 64) as (_, calls, ask):
        event = interaction()
        await ask(event, ' '.join('https://youtu.be/' + key for key in keys), json_output=True)
        reply = event.edit_original_response.await_args.kwargs
        assert len(reply['content'].encode('utf-16-le')) <= 4000 and len(calls) == 1
        assert reply['content'].count('&t=') == 6 and len(reply['attachments']) == 1
        assert reply['content'].count('Transcript obtained') == 3


@pytest.mark.asyncio
@pytest.mark.parametrize('case', ['first', 'all', 'correction', 'orphan', 'unrelated', 'wrong_index'])
async def test_source_passages_are_independent_of_upstream_claims(config_factory, tmp_path, caplog, case):
    question = '第一間每月租多少？' if case == 'first' else '三間加起來每月租多少？'
    lines = [question, '大約五萬元。']
    if case in ('correction', 'wrong_index'):
        lines = ['三間合計曾說五萬。', '後來更正為十二萬。']
    if case == 'orphan':
        lines = lines[1:]
    if case == 'unrelated':
        lines = ['拍攝地點在台北。', '開幕當天天氣晴朗。']
    segments = [{'start': start, 'end': start + 4, 'text': phrase}
                for start, phrase in zip((72, 200), lines)]
    track = {'status': 'complete', 'segments': segments}
    if case in ('correction', 'wrong_index'):
        # A real long transcript needs operator-reviewed verbatim ranges.
        segments.insert(0, {'start': 0, 'end': 70, 'text': '其他內容。' * 100})
        track['passages'] = [{'videoId': A, 'first': 2, 'lines': lines,
                              'focus': 4 if case == 'wrong_index' else 3}]
    archive(tmp_path, A, transcript=track)
    archive(tmp_path, B, description='另一次訪問。')
    model = f'請留意租約。[03:20](https://youtu.be/{B}?t=200) [01:12](https://youtu.be/{A}?t=72)'
    if case in ('first', 'all'):
        block = json.dumps({A: {'context': lines, 'cite': [lines[1]]}}, ensure_ascii=False)
        model += '\n```video-quotes\n' + block + '\n```'
    async with session(config_factory, text=model) as (rt, calls, ask):
        event = interaction()
        await ask(event, f'比較 https://youtu.be/{A}?t=42 https://youtu.be/{B}', public=False)
        output = event.edit_original_response.await_args.kwargs['content']
        assert [route for route, _ in calls] == ['chat-with-ai']
        report = rt.usage_meter.report(export=True)
        assert report['questions'] == report['calls'] == 1
        assert not rt.history.items and '另一次訪問' in output
        assert all(p not in str(calls) + report['csv'].decode() + caplog.text for p in lines)
        assert f'{B}&t=' not in output and '&t=42s' not in output and '&t=72s' not in output
        assert '請留意租約' in output and '已取得逐字稿' in output
        if case in ('first', 'all', 'correction'):
            assert output.count('&t=') == 1
            assert output.index(lines[0]) < output.index(f'{A}&t=200s') < output.index(lines[1])
            assert '其他內容' not in output
            assert ('模型選段' in output) == (case in ('first', 'all'))
            assert ('管理員標註' in output) == (case == 'correction')
        else:
            assert '&t=' not in output


@pytest.mark.asyncio
@pytest.mark.parametrize('reply', [True, False])
async def test_message_uses_current_destination_for_evidence(config_factory, monkeypatch, tmp_path, reply):
    from test_access_reply import reference
    from test_parity import fake_discord
    from test_video_routing import OPTIONS, check_route, no_pages

    fake_discord(monkeypatch)
    rt, calls = service(config_factory, **(OPTIONS | dict(ui_locale='zh-TW')))
    guards = no_pages(monkeypatch, rt)
    client = build_client(rt.cfg, rt)
    try:
        archive(tmp_path, A, description='新店開張。')
        archive(tmp_path, B, description='只在被引用的訊息。')
        msg = Message(content=('' if reply else '<@999> ') + f'摘要 [影片](https://youtu.be/{A})',
                      mentioned=not reply)
        if reply:
            reference(msg, uid=999, bot=True, text=f'https://youtu.be/{B}')
        await client.on_message(msg)
        result = msg.original.edit.await_args.kwargs['content']
        check_route(rt, calls, guards, 'chat-with-ai')
        assert '僅依影片說明欄' in result and '新店開張' in result
        assert '只在被引用' not in result and B not in result and not rt.history.items
    finally:
        await client.close()
