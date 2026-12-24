"""Exercise the private slash reply, metered transport and source notes together."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from test_video_evidence import inline_answer
from test_video_reply import (A, B, archive, evidence, interaction, no_external_configuration,
                              session)


pytestmark = pytest.mark.asyncio
VIDEO = 'https://youtu.be/' + A
OTHER = 'https://youtu.be/' + B
TRACKING = 'NEVERPASS917'
LOCAL = 'LocalNote580'
ATTACHED = 'InvoiceDraft833'
ANSWER = 'Response294'


async def turn(context, monkeypatch, caplog, question, answer, *, attachment=None,
               json_output=False, repair=False):
    """Only the current destination has a local record. No public lookup is needed."""
    local = AsyncMock(wraps=evidence.local_source)
    remote = AsyncMock(return_value={})
    monkeypatch.setattr(evidence, 'local_source', local)
    monkeypatch.setattr(evidence, 'public_sources', remote)
    caplog.set_level('INFO')
    event = interaction()
    async with session(context, text=answer, repair=repair) as (rt, calls, ask):
        await ask(event, question, public=False, web='off', attachment=attachment,
                  json_output=json_output)
        event.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        event.edit_original_response.assert_awaited_once()
        event.followup.send.assert_not_awaited()
        result = event.edit_original_response.await_args.kwargs
        local.assert_awaited_once_with(A)
        remote.assert_not_awaited()
        assert [route for route, _ in calls] == ['chat-with-ai'] + ['completions'] * repair
        payload = calls[0][1]['promptObject']
        assert payload['settings']['webSearchSettings']['webSearch'] is False
        assert payload['settings']['withMemories'] is False
        assert payload['attachments'] == {'images': [], 'files': []}
        prompt = payload['prompt']
        assert VIDEO in prompt
        if repair:
            assert 'tools' not in calls[1][1]
            assert ANSWER in calls[1][1]['messages'][-1]['content']
        for value in (B, TRACKING, LOCAL):
            assert value not in str(calls)
        assert B not in result['content'] and TRACKING not in result['content']
        meter = rt.usage_meter.report(export=True)
        assert rt.quota.counts(event.user.id) == (1, 1)
        assert meter['questions'] == 1 and meter['calls'] == len(calls)
        assert not rt.history.items
        for value in (A, B, TRACKING, LOCAL, ATTACHED, ANSWER):
            assert value not in caplog.text + meter['csv'].decode()
        return result, prompt


@pytest.mark.parametrize('separator', [',', '\n', '，'])
async def test_masked_links_preserve_the_adjacent_correction(
        config_factory, tmp_path, monkeypatch, caplog, separator):
    # Commas inside a query are part of the masked destination, even when
    # a separate amount follows a different URL with no ASCII whitespace.
    label = f'[說明 {OTHER}{separator}49100元 以後]({VIDEO}?list=a,{TRACKING})'
    question = f'請補充說明：本期調整的費用是多少？ {label}'
    description = (f'{LOCAL} 並未收取 63000 元。更正資料見 https://example.invalid/bill'
                   f'{separator}84200元。核對 https://example.invalid/?ids=ab,{TRACKING}&v={B}')
    archive(tmp_path, A, description=description)
    text = (f'{ANSWER} 非 72000 元，訂正見 {OTHER}{separator}91300元。'
            f'另附[調整表]({OTHER}?a=red,{TRACKING}&v={B})')
    result, prompt = await turn(config_factory, monkeypatch, caplog, question, text)
    fields, body = inline_answer(result['content'])
    assert '49100元' in prompt and '以後' in prompt
    assert '84200元' not in prompt
    assert '使用者提供的資料' not in fields and '逐字稿取得狀態未確認' in fields
    assert LOCAL in fields and '並未收取 63000 元' in fields and '84200元' in fields
    assert ANSWER in body and '非 72000 元' in body and '91300元' in body and '調整表' in body
    assert 'https://' not in fields + body and 'example.invalid' not in fields


@pytest.mark.parametrize('mode', ['text', 'json', 'repair'])
async def test_local_attachment_does_not_add_a_video_or_change_an_export(
        config_factory, tmp_path, monkeypatch, caplog, mode):
    note = f'{LOCAL} 預告 09:35，取消後改為\n10:20 報到，11:40 進場。'
    archive(tmp_path, A, description=note)
    data = (f'{ATTACHED} 請核對 {OTHER},39600元。不是 52000 元。\n'
            f'收據 {OTHER}?items=one,{TRACKING}&v={B}\n'
            f'附件 <https://youtube.com/watch?x=)&v={B}&tag={TRACKING}>,38100元。\n總計以原始資料為準。').encode()
    attachment = SimpleNamespace(filename='draft.txt', size=len(data), read=AsyncMock(return_value=data))
    obj = {'message': ANSWER, 'time': '10:20', 'amount': 39600, 'hasTranscript': True}
    text = json.dumps(obj) if mode == 'json' else ANSWER
    result, prompt = await turn(config_factory, monkeypatch, caplog, f'核對明細 {VIDEO}', text,
                                attachment=attachment, json_output=mode != 'text', repair=mode == 'repair')
    attachment.read.assert_awaited_once()
    assert all(part in prompt for part in (ATTACHED, '39600元', '不是 52000 元', '38100元', '總計以原始資料為準'))
    assert '09:35' not in prompt and '11:40' not in prompt
    note = result['content']
    assert '使用者提供的資料' in note and '逐字稿取得狀態未確認' in note and LOCAL in note
    assert '已取得逐字稿' not in note and '說明欄章節' not in note and '&t=' not in note
    assert note.index('09:35') < note.index('10:20') < note.index('11:40')
    if mode == 'text':
        assert not result.get('attachments') and ANSWER in note
    else:
        file, = result['attachments']
        assert file.filename == 'answer.json'
        assert json.loads(file.fp.getvalue()) == (obj if mode == 'json' else {'ok': True})
        assert ANSWER not in note and 'hasTranscript' not in note


@pytest.mark.parametrize('selector', ['model', 'operator'])
@pytest.mark.parametrize('amount, changed, expected', [
    ('37 箱', False, True), ('37 袋', False, True),
    ('37', False, True), ('37 箱', True, False),
])
async def test_quantity_correction_requires_exact_selection_from_the_same_export(
        config_factory, tmp_path, monkeypatch, caplog, selector, amount, changed, expected):
    lines = [f'{LOCAL} 上週提案是 14 箱。', '並未採用上週提案。', f'最終更正為 {amount}。']
    transcript = {'status': 'complete', 'segments': [
        {'start': start, 'end': start + 3, 'text': line}
        for start, line in zip((31, 87, 126), lines)]}
    proposed = [*lines[:-1], '最終更正為 37 件。'] if changed else lines
    text = ANSWER
    if selector == 'operator':
        transcript['passages'] = [{'videoId': A, 'first': 1, 'focus': 3, 'lines': proposed}]
    else:
        proposal = {A: {'context': proposed, 'cite': proposed[-1:]}}
        text += '\n```video-quotes\n' + json.dumps(proposal, ensure_ascii=False) + '\n```'
    archive(tmp_path, A, transcript=transcript)
    result, prompt = await turn(config_factory, monkeypatch, caplog, f'最後確認的出貨數量是多少？ {VIDEO}', text)
    assert all(line not in prompt for line in lines)
    fields, body = inline_answer(result['content'])
    assert body == ANSWER and '已取得逐字稿' in fields
    assert '37 件' not in fields and 'video-quotes' not in fields
    assert fields.index(lines[0]) < fields.index(lines[1]) < fields.index(lines[2])
    assert fields.count('&t=') == int(expected)
    if expected:
        assert ('模型選段' if selector == 'model' else '管理員標註') in fields
        assert any(f'{A}&t=126s' in row and lines[-1] in row for row in fields.splitlines())
    else:
        assert '關聯未確認' in fields
