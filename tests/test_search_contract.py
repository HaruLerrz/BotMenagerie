import pytest
from link_fixtures import USER, answer
from test_search_modes import service
from test_parity import call, sse

@pytest.mark.asyncio
@pytest.mark.parametrize("case", [
    "control", "literal", "negative", "python", "english", "url", "id", "video",
    "auto_video", "off", "off_video", "on", "on_video", "tool", "no_tool"
])
async def test_search_contract(config_factory, case, tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_EVIDENCE_DIR", str(tmp_path))
    monkeypatch.delenv("YOUTUBE_PUBLIC_METADATA", raising=False)
    monkeypatch.delenv("YOUTUBE_DATA_API_KEY", raising=False)
    mode = case.split("_")[0] if case.startswith(("on", "off")) else "auto"
    video = case in {"id", "video", "auto_video", "off_video", "on_video"}
    topic = {"literal": "請把天氣翻成英文", "negative": "不要搜尋，只翻譯這句",
             "python": '解釋 print("latest")', "english": "what is weathering?",
             "url": "翻譯 https://example.org/weather 字串", "tool": "核對這個數字",
             "off": "查一下新聞", "video": "請把天氣翻成英文", "off_video": "最新新聞",
             "no_tool": "解釋 latest 一字"
             }.get(case, "請把氣候翻成英文")
    if video:
        topic += " https://youtu.be/" + ("weather1234" if case == "id" else "demoA000001")
    stream = [sse([call("web_search")])] if case == "tool" else [answer()]
    rt, calls = service(config_factory, stream=stream, auto_search_tool_enabled=case != "no_tool")
    try:
        await rt.ask(**USER, web=mode, question=topic)
        report = rt.usage_meter.report()
    finally:
        await rt.close()
    expected = (["completions", "chat-with-ai"] if case == "tool" else
                ["chat-with-ai"] if video or mode == "on" else ["completions"])
    assert [r for r, _ in calls] == expected
    for route, data in calls:
        if route == "chat-with-ai":
            settings = data["promptObject"]["settings"]["webSearchSettings"]
            assert settings["webSearch"] is (mode == "on" or case == "tool")
        else:
            tools = [t["function"]["name"] for t in data.get("tools", [])]
            assert ("web_search" in tools) == (mode == "auto" and case != "no_tool")
    assert report["questions"] == 1 and report["calls"] == len(calls)
