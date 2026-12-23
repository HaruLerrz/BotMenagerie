import json
import pytest
from test_video_reply import A, archive, interaction, session, no_external_configuration

@pytest.mark.asyncio
@pytest.mark.parametrize("lane", ["reply", "description", "json"])
@pytest.mark.parametrize("term", ["原稿", "字幕", "指令", "逐字稿", "captions"])
async def test_word_swap(config_factory, tmp_path, term, lane):
    line = f"這次{term}校對費由三萬更正為九萬元。"
    obj = {"trip": {"start": "台北站", "seconds": 1500, "departure": "12:30"}, "item": line}
    if lane == "description":
        archive(tmp_path, A, description=line)
    model = {"reply": line, "description": "請核對來源。", "json": json.dumps(obj, ensure_ascii=False)}[lane]
    event = interaction()
    async with session(config_factory, text=model) as (_, calls, ask):
        await ask(event, f"整理費用 https://youtu.be/{A}", public=False, web="off", json_output=lane=="json")
        out = event.edit_original_response.await_args.kwargs
        assert [r for r, _ in calls] == ["chat-with-ai"]
        assert "逐字稿取得狀態未確認" in out["content"] and "&t=" not in out["content"]
        if lane == "json":
            files = [f for f in out["attachments"] if f.filename.endswith("answer.json")]
            assert len(files) == 1 and json.loads(files[0].fp.getvalue()) == obj
        else:
            assert line in out["content"]
            if lane == "description":
                assert "僅依影片說明欄" in out["content"] and line not in str(calls)

@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["none", "verified", "mismatch"])
async def test_same_text_different_evidence(config_factory, tmp_path, case):
    lines = ["第一間每月租多少？", "大約五萬元。"]
    track = {"status": "complete", "segments": [
        {"start": n, "end": n+4, "text": s} for n, s in zip((72, 200), lines)]}
    if case != "none":
        ref = lines if case == "verified" else [lines[0], "大約六萬元。"]
        track["passages"] = [{"videoId": A, "first": 1, "lines": ref, "focus": 2}]
    archive(tmp_path, A, transcript=track)
    event = interaction()
    async with session(config_factory, text="請核對原文。") as (_, calls, ask):
        await ask(event, f"第一間每月租多少？ https://youtu.be/{A}", public=False, web="off")
        text = event.edit_original_response.await_args.kwargs["content"]
        assert [r for r, _ in calls] == ["chat-with-ai"]
        assert "已取得逐字稿" in text and lines[1] not in str(calls)
        if case == "verified":
            assert text.count("&t=") == 1 and f"{A}&t=200s" in text and all(s in text for s in lines)
        else:
            assert "&t=" not in text
