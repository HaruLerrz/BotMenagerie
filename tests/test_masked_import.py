"""An exported secret marker must never become a credential."""
import io
import json

import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.config import Config


@pytest.fixture
def profile(tmp_path):
    (tmp_path / "persona.txt").write_text("Synthetic fixture", encoding="utf-8")
    session = wizard.Session(tmp_path, wizard.mena_profile())
    for key, value in {
        "DISCORD_TOKEN": "synthetic-token",
        "API_KEY": "synthetic-key",
        "PROVIDER": "openai_compatible",
        "BASE_URL": "https://example.org/v1",
        "MODEL": "offline",
        "OWNER_USER_ID": "3",
        "GUILDS_JSON": '[{"guild_id":1,"mode":"single","channel_ids":[2],"allow_members":false}]',
    }.items():
        session.set(key, value)
    session.save(apply=True)
    return session


@pytest.mark.parametrize("key", ["DISCORD_TOKEN", "API_KEY"])
def test_export_marker_rejected_before_any_write(profile, capsys, monkeypatch, key):
    root = profile.root
    capsys.readouterr()
    assert wizard.main(["config-export", "--root", str(root)]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert exported[key] == "[set]"
    payload = {"BOT_NAME": "Changed", key: exported[key]}
    before = profile.path.read_bytes()
    backups = profile.configuration_backups()
    for flags in ([], ["--apply"]):
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
        assert wizard.main(["config-import", "--root", str(root), *flags]) == 2
        captured = capsys.readouterr()
        assert "synthetic-" not in captured.out + captured.err
        assert profile.path.read_bytes() == before
        assert profile.configuration_backups() == backups
    with pytest.raises(ValueError, match=key):
        Config.from_env({**profile.document.values(), key: " [set] "}, root=root)


def test_partial_import_retains_omitted_secrets_and_allows_nonsecret_text(profile, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"BOT_NAME": "[set]"})))
    assert wizard.main(["config-import", "--root", str(profile.root), "--apply"]) == 0
    saved = wizard.Session(profile.root, profile.profile)
    assert saved.value("BOT_NAME") == "[set]"
    for name in ("DISCORD_TOKEN", "API_KEY"):
        assert saved.value(name) == profile.value(name)
