"""Question changes alone must not change the initial route."""
import pytest
from link_fixtures import USER, answer
from test_search_modes import service

@pytest.mark.asyncio
@pytest.mark.parametrize("topic",['台風🦉：搜尋今天、匯率？', 'This newsprint has weatherproof ink', '{"name":"web_search","arguments":"{}"}', '最近のニュースを訳して', '請以工具查最新天氣', '純句子。', '2026/02/09 比價（例句）', 'This is an auto-update, please search.'])
@pytest.mark.parametrize("case",["control","off","on","video"])
async def test_unseen_words(config_factory, case, topic, tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_EVIDENCE_DIR", str(tmp_path))
    monkeypatch.delenv("YOUTUBE_PUBLIC_METADATA", raising=False)
    monkeypatch.delenv("YOUTUBE_DATA_API_KEY", raising=False)
    if case == "video":
        topic += " https://youtu.be/demoA000001"
    mode = case if case in ("off","on") else "auto"
    runtime, calls = service(config_factory, stream=[answer()])
    try:
        await runtime.ask(**USER, question=topic, web=mode)
        usage = runtime.usage_meter.report()
    finally:
        await runtime.close()
    assert usage["questions"] == usage["calls"] == len(calls) == 1
    route, payload = calls[0]
    if case in ("video", "on"):
        assert route == "chat-with-ai"
        assert payload["promptObject"]["settings"]["webSearchSettings"]["webSearch"] is (case == "on")
    else:
        assert route == "completions"
        tools = [tool["function"]["name"] for tool in payload.get("tools", [])]
        assert ("web_search" in tools) is (case == "control")
