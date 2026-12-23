import json, pytest
from test_video_reply import A, B, archive, interaction, session, no_external_configuration

@pytest.mark.asyncio
@pytest.mark.parametrize('case', [
    'coding', 'answer', 'seconds', 'description', 'other', 'orphan', 'label',
    'normal', 'paired', 'single'
])
async def test_review_yt(config_factory, tmp_path, case):
    model = {'coding': '用 rows[1:15] 取資料。',
             'answer': '原估成本是五萬元，加入字幕費後更正為十二萬元。',
             'seconds': '小火煮 30 秒，再靜置 15 秒。'}.get(case, '請核對原文。')
    if case == 'description':
        archive(tmp_path, A, description='三店合計月租五萬元。更正：字幕誤植，實際月租十二萬元。')
    rows = {'other': ['倉庫離車站 5 公里。', '訪談結束。'],
            'orphan': ['外面雨停了。', '大約五萬元。'],
            'paired': ['第一間每月租多少？', '大約五萬元。'],
            'single': ['大約五萬元。']}.get(case)
    if rows:
        archive(tmp_path, A, transcript={'status': 'complete', 'segments': [
            {'start': s, 'end': s+4, 'text': t} for s, t in zip((72, 200), rows)]})
    url = 'https://youtu.be/' + A
    if case == 'label':
        url = f'[https://youtu.be/{B}]({url})'
    event = interaction()
    async with session(config_factory, text=model) as (_, calls, ask):
        await ask(event, ('第一間月租多少？' if rows else '整理重點。') + ' ' + url, public=False, web='off')
        out = event.edit_original_response.await_args.kwargs['content']
        assert len(calls) == 1
        if case == 'label':
            assert A in str(calls[0][1]) and B not in str(calls[0][1])
        elif case == 'description':
            assert '十二萬元' in out
        elif case == 'paired':
            assert "已取得逐字稿" in out and "&t=" not in out
        elif rows:
            assert '&t=' not in out
        else:
            assert model in out
