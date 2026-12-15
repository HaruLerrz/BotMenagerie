from pathlib import Path
from dataclasses import replace
import pytest
from botmenagerie.config import Config


@pytest.fixture
def config(tmp_path):
    (tmp_path / "persona.txt").write_text("A friendly example assistant.", encoding="utf-8")
    values = dict(UI_LOCALE="en", PROVIDER="openai", MODEL="example-model", API_KEY="fake-test-token",
                  DISCORD_TOKEN="fake-discord-token", DISCORD_GUILD_ID="101", DISCORD_CHANNEL_ID="202",
                  OWNER_USER_ID="303", ALLOW_MEMBERS="false", PROMPT_FILE="persona.txt", DATA_DIR=str(tmp_path / "data"))
    return Config.from_env(values, root=tmp_path)


@pytest.fixture
def config_factory(config):
    def factory(provider: str, **overrides):
        from botmenagerie.config import PRESET_URLS
        base = PRESET_URLS.get(provider, "")
        if provider == "azure":
            base = "https://fake.openai.azure.com/openai/v1"
        if provider == "openai_compatible":
            base = "https://gateway.invalid/v1"
        fields = {"provider": provider, "base_url": base, "api_key": "fake-test-token"}
        fields.update(overrides)
        return replace(config, **fields)
    return factory
