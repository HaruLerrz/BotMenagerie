"""Offline checks through the slash command. No network or real services."""
import json, pytest
from test_video_reply import A, B, archive, interaction, no_external_configuration, session
VIDEO = 'https://youtu.be/' + A
OTHER = 'https://youtu.be/' + B

@pytest.mark.asyncio
@pytest.mark.parametrize('case', ['schedule', 'comma', 'combo', 'normal', 'claim', 'discount', 'pasted', 'clock', 'label', 'covert', 'english', 'plain', 'code', 'currency', 'quote', 'currency2'])
async def test_phrases(config_factory, tmp_path, case):
    desc = ''
    question = f'簡述 [片頭 {OTHER} 片尾]({VIDEO}) 結論'
    track = None
    expected = []
    answer = '請依據說明欄核對。'
    if case == 'label':
        question = f'摘要 [片頭 {OTHER}?t=99 片尾]({VIDEO}?start=50)'
        expected = ['逐字稿取得狀態未確認', '請依據說明欄核對。']
    if case == 'plain':
        expected = ['逐字稿取得狀態未確認', '請依據說明欄核對。']
    if case == 'schedule':
        desc = '勘誤。週末場次原訂 11:45 開場，本週起改為\n12:30 開場，13:15 進入抽獎。'
        expected = ['12:30', '13:15']
    if case == 'comma':
        desc = '原訂五萬元。勘誤見 https://example.invalid,120000元才是更新後金額。'
        expected = ['120000元']
    if case == 'normal':
        desc = '正價原訂 150 元， 更正為 200 元。'
        expected = ['200 元']
    if case == 'combo':
        desc = '舊價5萬。改為 https://example.invalid/2026，12萬元。'
        expected = ['12萬元']
    if case == 'currency':
        answer = f'根據 {OTHER},120000元才是更新後金額。'
        expected = ['120000元']
    if case == 'currency2':
        answer = f'根據 <{OTHER}>,120000元才是更新後金額。'
        expected = ['120000元']
    if case == 'claim':
        answer = '原報每席 300 元，核對字幕後更正為 460 元。'
        expected = [answer]
    if case == 'pasted':
        question = f'請補充說明：這部片在談什麼？ {VIDEO}'
    if case == 'clock':
        answer = '我的班車 12:30 開，頻率 1:15，候車 30 秒。'
        expected = [answer]
    if case == 'discount':
        answer = '標價為 USD 100，轉成原稿後只有 5% 折扣。'
        expected = [answer]
    if case == 'code':
        answer = '腳本 `rows[1:15]`，原始資料 100 張。'
        expected = ['rows[1:15]', '100 張']
    if case == 'covert':
        answer = '時刻表 [12:30](https://example.invalid/abc) 發車'
        expected = ['12:30']
    if case == 'english':
        answer = 'Film captions: editor cut from 70% to 65%.'
        expected = [answer]
    if case == 'quote':
        lines = ['第 3 店租金是 18000 元嗎？', '不對，勘誤後為 24000 元。']
        track = {'status': 'complete', 'segments': [{'start': n, 'end': n + 4, 'text': v} for v, n in zip(lines, [52, 118])]}
        answer += '\n```video-quotes\n' + json.dumps({A: {'context': lines, 'cite': [lines[1]]}}, ensure_ascii=False) + '\n```'
        expected = ['&t=118s', *lines]
    if desc or track:
        archive(tmp_path, A, description=desc, transcript=track)
    event = interaction()
    async with session(config_factory, text=answer) as (rt, calls, ask):
        await ask(event, question, public=False, web='off')
        assert [r for r, _ in calls] == ['chat-with-ai']
        prompt = calls[0][1]['promptObject']['prompt']
        assert A in prompt and B not in prompt and (case == 'pasted' or ('片頭' in prompt and '片尾' in prompt))
        if desc:
            assert desc not in prompt
        actual = event.edit_original_response.await_args.kwargs['content']
        assert all((t in actual for t in expected))
        if case == 'pasted':
            assert '使用者提供的資料' not in actual

@pytest.mark.asyncio
@pytest.mark.parametrize('case', ['oneline', 'oneline2', 'ordinary', 'translation', 'material', 'validchapter', 'alt_punct', 'amount_after_colon'])
async def test_control(config_factory, tmp_path, case):
    desc = ''
    question = f'簡述 {VIDEO}'
    expected = []
    material = False
    if case == 'oneline':
        desc = '勘誤。週末場次原訂 11:45 開場，本週起改為 12:30 開場，13:15 進入抽獎。'
        expected = ['12:30', '13:15']
    if case == 'oneline2':
        desc = '勘誤。週末場次原訂 11:45 開場，本週起改為\n下午 12:30 開場，13:15 進入抽獎。'
        expected = ['12:30', '13:15']
    if case == 'ordinary':
        question = f'請補充解釋：這部片在談什麼？ {VIDEO}'
    if case == 'translation':
        question = f'請解釋下列功能：這部片有多語字幕嗎？ {VIDEO}'
    if case == 'material':
        question = f'{VIDEO} 逐字稿：一台手機五萬元。'
        material = True
    if case == 'validchapter':
        desc = '00:00 開場\n01:15 進入抽獎。'
        expected = ['說明欄章節', '00:00', '01:15']
    if case == 'alt_punct':
        desc = '原訂五萬元。勘誤見 https://example.invalid，120000元才是更新後金額。'
        expected = ['120000元']
    if case == 'amount_after_colon':
        desc = '原訂五萬元。勘誤見 https://example.invalid, 120000元才是更新後金額。'
        expected = ['120000元']
    if desc:
        archive(tmp_path, A, description=desc)
    event = interaction()
    async with session(config_factory, text='請核對原文。') as (rt, calls, ask):
        await ask(event, question, public=False, web='off')
        assert [r for r, _ in calls] == ['chat-with-ai']
        prompt = calls[0][1]['promptObject']['prompt']
        assert A in prompt
        if desc:
            assert desc not in prompt
        actual = event.edit_original_response.await_args.kwargs['content']
        assert all((t in actual for t in expected))
        assert ('使用者提供的資料' in actual) == material
