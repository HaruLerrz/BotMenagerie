from pathlib import Path
import pytest
from botmenagerie.config import Config, SUPPORTED, PRESET_URLS


def _env():
    return {"PROVIDER": "openai", "MODEL": "model", "API_KEY": "fake",
            "DISCORD_TOKEN": "bot", "DISCORD_GUILD_ID": "1", "DISCORD_CHANNEL_ID": "2", "OWNER_USER_ID": "3"}


def test_all_13_adapters_present():
    assert len(SUPPORTED) == 13
    assert set(("openai", "azure", "bedrock", "gemini", "vertex", "anthropic", "onemin", "openrouter", "deepseek", "groq", "ollama", "lmstudio", "openai_compatible")) == set(SUPPORTED)


def test_defaults_and_secret_display(config):
    assert config.command_group == "menagerie"
    assert config.allow_members is False
    assert "fake-test-token" not in config.public_description()
    assert config.user_daily_limit == 0


def test_missing_credentials_rejected(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    env = _env()
    env.pop("API_KEY")
    with pytest.raises(ValueError, match="API_KEY"):
        Config.from_env(env, root=tmp_path)


@pytest.mark.parametrize("k,value", [("MAX_CONCURRENT", "0"), ("COMMAND_GROUP", "Not Valid"),
                                ("ALLOW_MEMBERS", "perhaps"), ("HISTORY_TTL_SECONDS", "0"),
                                ("USER_DAILY_LIMIT", "-1")])
def test_bad_settings(tmp_path, k, value):
    (tmp_path / "persona.txt").write_text("prompt")
    with pytest.raises(ValueError):
        Config.from_env(_env() | {k: value}, root=tmp_path)


def test_https_by_default_and_explicit_local_http(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    with pytest.raises(ValueError, match="HTTPS"):
        Config.from_env(_env() | {"PROVIDER": "openai_compatible", "BASE_URL": "http://api.invalid/v1"}, root=tmp_path)
    c = Config.from_env(_env() | {"PROVIDER": "openai_compatible", "BASE_URL": "http://localhost:4000/v1"}, root=tmp_path)
    assert c.base_url == "http://localhost:4000/v1"
    c = Config.from_env(_env() | {"PROVIDER": "openai_compatible", "BASE_URL": "http://host.docker.internal:11434/v1", "ALLOW_INSECURE_HTTP": "true"}, root=tmp_path)
    assert c.base_url.endswith(":11434/v1")


def test_reject_credentials_embedded_in_url(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    with pytest.raises(ValueError, match="BASE_URL"):
        Config.from_env(_env() | {"BASE_URL": "https://user:pass@api.invalid/v1"}, root=tmp_path)


def test_persona_no_symlink(tmp_path):
    (tmp_path / "actual.txt").write_text("prompt")
    try:
        (tmp_path / "persona.txt").symlink_to(tmp_path / "actual.txt")
    except OSError:
        pytest.skip("Symlink creation is restricted on this host")
    with pytest.raises(ValueError, match="PROMPT_FILE"):
        Config.from_env(_env(), root=tmp_path)


def test_vertex_and_bedrock_require_identity_config(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    with pytest.raises(ValueError, match="GOOGLE_CLOUD_PROJECT"):
        Config.from_env(_env() | {"PROVIDER": "vertex", "API_KEY": ""}, root=tmp_path)
    with pytest.raises(ValueError, match="AWS_REGION"):
        Config.from_env(_env() | {"PROVIDER": "bedrock", "API_KEY": ""}, root=tmp_path)


def test_local_adapters_can_be_keyless(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    for provider in ("ollama", "lmstudio"):
        cfg = Config.from_env(_env() | {"PROVIDER": provider, "API_KEY": ""}, root=tmp_path)
        assert cfg.base_url.startswith("http://127.0.0.1:")


def test_unsupported_provider_and_placeholder_model(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    with pytest.raises(ValueError, match="PROVIDER"):
        Config.from_env(_env() | {"PROVIDER": "mystery"}, root=tmp_path)
    with pytest.raises(ValueError, match="MODEL"):
        Config.from_env(_env() | {"MODEL": "replace_with_your_model_name"}, root=tmp_path)


def test_custom_compatible_endpoint_can_be_keyless(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    cfg = Config.from_env(_env() | {"PROVIDER": "openai_compatible", "BASE_URL": "https://example.invalid/v1", "API_KEY": ""}, root=tmp_path)
    assert cfg.api_key == ""


def test_generic_timezone_config(tmp_path):
    (tmp_path / "persona.txt").write_text("prompt")
    cfg = Config.from_env(_env() | {"TIMEZONE":"Asia/Taipei"}, root=tmp_path)
    assert cfg.timezone_name == "Asia/Taipei"
    with pytest.raises(ValueError, match="TIMEZONE"):
        Config.from_env(_env() | {"TIMEZONE":"not/a/zone"}, root=tmp_path)
