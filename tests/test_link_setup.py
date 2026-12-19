"""Opt-in URL settings must agree in profiles, terminal, CLI and runtime."""
import io
import json
import sys

import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.config import Config

FLAG = "URL_READ_ENABLED"
LIMIT = "URL_READ_MAX_LINKS"


@pytest.fixture
def legacy(tmp_path):
    (tmp_path / "persona.txt").write_text("Local fixture", encoding="utf-8")
    (tmp_path / ".env").write_bytes(
        b"# keep this comment\r\nCUSTOM_SETTING=preserved\r\n"
        b"DISCORD_TOKEN=fake-test-token\r\nOWNER_USER_ID=123\r\n"
        b"DISCORD_GUILD_ID=111\r\nDISCORD_CHANNEL_ID=222\r\n"
        b"MODEL=test\r\nAPI_KEY=fake-test-key\r\n"
    )
    return wizard.Session(tmp_path, wizard.mena_profile())


def runtime(session):
    return Config.from_env(session.document.values(), root=session.root)


def test_template_and_legacy(legacy, tmp_path, capsys):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    assert wizard.main(["init", "--root", str(fresh), "--apply"]) == 0
    new = wizard.Session(fresh, legacy.profile)
    assert len(new.fields) == 80
    assert new.document.values()[FLAG] == "false"
    assert new.document.values()[LIMIT] == "8"
    assert (legacy.value(FLAG), legacy.value(LIMIT)) == ("false", "8")
    assert not runtime(legacy).url_read_enabled and runtime(legacy).url_read_max_links == 8
    assert not legacy.preview()
    assert wizard.main(["list", "--root", str(tmp_path)]) == 0
    listing = capsys.readouterr().out
    assert all(key + " [unset]" in listing for key in (FLAG, LIMIT))
    assert wizard.main(["config-export", "--root", str(tmp_path)]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert (exported[FLAG], exported[LIMIT]) == ("false", "8")
    assert exported["API_KEY"] == "[set]"
    legacy.set("MODEL", "other-test")
    legacy.save(apply=True)
    assert b"URL_READ_" not in legacy.path.read_bytes()
    assert not runtime(legacy).url_read_enabled


@pytest.mark.parametrize("key,value", [(LIMIT, "0"), (LIMIT, "9"), (LIMIT, "2.5"), (FLAG, "maybe")])
def test_invalid_not_saved(legacy, key, value):
    before = legacy.path.read_bytes()
    legacy.set(key, value)
    for apply in (False, True):
        with pytest.raises(wizard.SetupError):
            legacy.save(apply=apply)
        assert legacy.path.read_bytes() == before


def test_cli_preview_save_and_readback(legacy, monkeypatch, capsys):
    root = ["--root", str(legacy.root)]
    for key, value in [(LIMIT, "1"), (FLAG, "true")]:
        args = ["set", *root, "--key", key, "--stdin-value"]
        before = legacy.path.read_bytes()
        monkeypatch.setattr(sys, "stdin", io.StringIO(value + "\n"))
        assert wizard.main(args) == 0
        assert legacy.path.read_bytes() == before
        monkeypatch.setattr(sys, "stdin", io.StringIO(value + "\n"))
        assert wizard.main([*args, "--apply"]) == 0
    assert wizard.main(["check", *root]) == 0
    assert "fake-test" not in capsys.readouterr().out
    cfg = runtime(wizard.Session(legacy.root, legacy.profile))
    assert cfg.url_read_enabled and cfg.url_read_max_links == 1
    assert legacy.path.read_bytes().startswith(legacy.original)


def test_terminal_edit_and_check(legacy, monkeypatch, capsys):
    def number(key):
        return str(list(legacy.fields).index(key) + 1)

    steps = iter([number(FLAG), "true", number(LIMIT), "2", "v", "s", "y", "q"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: next(steps))
    wizard.terminal(legacy)
    output = capsys.readouterr().out
    assert FLAG + ": false" in output and LIMIT + ": 8" in output
    assert "Configuration valid" in output and "Saved" in output
    assert "fake-test" not in output
    cfg = runtime(wizard.Session(legacy.root, legacy.profile))
    assert cfg.url_read_enabled and cfg.url_read_max_links == 2
