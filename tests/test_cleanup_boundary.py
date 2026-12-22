import pytest
from link_fixtures import USER, answer
from test_search_modes import service
from botmenagerie.config import Config

@pytest.fixture(params=["default", "legacy"])
def config(request, tmp_path):
    (tmp_path / "persona.txt").write_text("Example.", encoding="utf-8")
    env = dict(UI_LOCALE="en", PROVIDER="openai", MODEL="example-model",
               API_KEY="fake", DISCORD_TOKEN="fake", DISCORD_GUILD_ID="101",
               DISCORD_CHANNEL_ID="202", OWNER_USER_ID="303", ALLOW_MEMBERS="false",
               PROMPT_FILE="persona.txt", DATA_DIR=str(tmp_path / "data"))
    if request.param == "legacy":
        env.update(PROSE_CLEANUP_ENABLED="true", COLLAPSE_EMOJI_JSON='["🌱"]',
                   REMOVE_EMOJI_JSON='["💦","不"]')
    return Config.from_env(env, root=tmp_path)

@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["引文「對不起對不起」", "逐字保留!!!", "請照錄「💦」", "表情🌱🌱", "請不要儲存", "核實一般文字", "`對不起對不起!!!💦`"])
async def test_preserve(config_factory, value):
    rt, calls = service(config_factory, stream=[answer(value)], history_enabled=True)
    try:
        reply = await rt.ask(**USER, web="off", question="逐字照錄")
        history = rt.history.get((101, 202, 303, False))[-1].content
        assert len(calls) == 1
        assert history == reply.text == value
    finally:
        await rt.close()
