"""Unit wording alone must not decide which exact, authorized quote is linked."""
import json, pytest
from test_video_reply import A, B, archive, interaction, no_external_configuration, session
VIDEO = 'https://youtu.be/' + A
OTHER = 'https://youtu.be/' + B

@pytest.mark.asyncio
@pytest.mark.parametrize("quantity, selected, jump", [
    ("18 人", True, True),
    ("18 位", True, True),
    ("18 名", True, True),
    ("18", True, False),
    ("18 人", False, False),
])
async def test_confirmed_quantity(config_factory, tmp_path, quantity, selected, jump):
    lines = ['這場活動預計開放多少人？', '本次預計開放 ' + quantity + '。']
    track = {'status': 'complete', 'segments': [{'start': n, 'end': n + 4, 'text': v} for v, n in zip(lines, [52, 118])]}
    answer = '請看原文。\n```video-quotes\n' + json.dumps({A: {'context': lines, 'cite': [lines[1]]}}, ensure_ascii=False) + '\n```'
    if not selected:
        answer = "請看原文。"
    archive(tmp_path, A, transcript=track)
    event = interaction()
    async with session(config_factory, text=answer) as (rt, calls, ask):
        await ask(event, '這場活動預計開放多少人？ ' + VIDEO, public=False, web='off')
        assert [r for r, _ in calls] == ['chat-with-ai']
        actual = event.edit_original_response.await_args.kwargs['content']
        assert "已取得逐字稿" in actual
        assert actual.count("&t=") == int(jump)
        if jump:
            assert f"{A}&t=118s" in actual
            assert all(line in actual for line in lines)
