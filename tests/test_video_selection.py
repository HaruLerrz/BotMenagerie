"""A verified selection depends on the source and position, not the words."""
import json

import pytest

from test_video_delivery_guard import VIDEO, turn
from test_video_evidence import inline_answer
from test_video_reply import A, B, archive, no_external_configuration

pytestmark = pytest.mark.asyncio
BODY = '請看原文。'
QUESTION = '請列出影片裡的原話。 ' + VIDEO
OPENING = '受訪者接著說。'


def track(*lines):
    return {'status': 'complete', 'segments': [
        {'start': start, 'end': start + 3, 'text': text}
        for start, text in zip((39, 127), lines, strict=True)]}


@pytest.mark.parametrize('selector', ['model', 'operator'])
@pytest.mark.parametrize('quote', [
    '目前店裡養三隻貓。', '目前店裡養3隻貓。', '他有五位員工。', '他有5位員工。',
    '他最後決定關店。', '雨停了。', '我改變主意了。',
    'Should we stay?', '海辺で待つ。', '☔',
])
async def test_verbatim_selection(config_factory, tmp_path, monkeypatch, caplog, selector, quote):
    lines = [OPENING, quote]
    transcript = track(*lines)
    answer = BODY
    if selector == 'model':
        proposal = {A: {'context': lines, 'cite': [quote]}}
        answer += '\n```video-quotes\n' + json.dumps(proposal, ensure_ascii=False) + '\n```'
    else:
        transcript['passages'] = [{'videoId': A, 'first': 1, 'lines': lines, 'focus': 2}]
    archive(tmp_path, A, transcript=transcript)

    # turn asserts exactly one metered model request and one local source read,
    # no extra public lookup, no history and a single private Discord response.
    result, prompt = await turn(config_factory, monkeypatch, caplog, QUESTION, answer)
    assert 'video-quotes' in prompt and all(line not in prompt for line in lines)
    fields, body = inline_answer(result['content'])
    assert body == BODY and 'video-quotes' not in fields
    assert '已取得逐字稿（授權匯出）' in fields and '上游回覆 · 未核實' in fields
    assert ('模型選段 · 僅核對原文與時間' in fields) == (selector == 'model')
    assert ('管理員標註' in fields) == (selector == 'operator')
    link = f'[02:07](<https://www.youtube.com/watch?v={A}&t=127s>)'
    assert fields.count('&t=') == 1 and f'「{OPENING}」\n{link} 「{quote}」' in fields


@pytest.mark.parametrize('case', ['wrong_video', 'no_focus', 'reversed', 'past_end', 'second'])
async def test_operator_must_locate_the_repeated_cue(
        config_factory, tmp_path, monkeypatch, caplog, case):
    # Identical lines are not an instruction to guess a position. Only an
    # explicit, valid index in the export can identify the second occurrence.
    quote = '條件不變。'
    transcript = track(quote, quote)
    item = {'videoId': A, 'first': 1, 'lines': [quote, quote], 'focus': 2}
    transcript['passages'] = [item]
    if case == 'wrong_video':
        item['videoId'] = B
    elif case == 'no_focus':
        del item['focus']
    elif case == 'reversed':
        transcript['passages'] = [
            {'videoId': A, 'first': index, 'lines': [quote], 'focus': index} for index in (2, 1)]
    elif case == 'past_end':
        transcript['segments'][-1]['end'] = 301  # Five-minute fixture.
    archive(tmp_path, A, transcript=transcript, description='本段訪談。')
    result, prompt = await turn(config_factory, monkeypatch, caplog, QUESTION, BODY)
    fields, body = inline_answer(result['content'])
    assert body == BODY and quote not in prompt
    if case == 'second':
        assert fields.count('&t=') == 1 and '管理員標註' in fields
        assert fields.index(quote) < fields.index(f'{A}&t=127s') < fields.rindex(quote)
    else:
        assert '&t=' not in fields and '管理員標註' not in fields
        if case == 'past_end':
            assert '逐字稿取得狀態未確認' in fields
        else:
            assert '關聯未確認' in fields and fields.count(quote) == 2
