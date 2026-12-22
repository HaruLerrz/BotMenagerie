"""Old output options are inert, including during a real local upgrade."""
import io
import json
import os
import sys
from unittest.mock import patch

import pytest

from botmenagerie import cli, setup_wizard as wizard
from botmenagerie.config import Config
from botmenagerie.output import TextNormalizer
from botmenagerie.setup_i18n import HELP
from botmenagerie.setup_model import behavior_defaults, template_bytes
from test_setting_states import session_at

RETIRED = {'PROSE_CLEANUP_ENABLED', 'COLLAPSE_EMOJI_JSON', 'REMOVE_EMOJI_JSON'}
BODY = '請不要儲存！對不起對不起!!!! 🌱🌱 💦💦'


def old_profile(root, invalid=False):
    switch = 'OLD_INVALID' if invalid else 'true'
    collapse = 'OLD_BROKEN' if invalid else '["🌱","OLD_A"]'
    remove = '[OLD_MISSING' if invalid else '["💦","不","OLD_B"]'
    rows = (f"export PROSE_CLEANUP_ENABLED = '{switch}'  # OLD_SWITCH\r\n"
            f"COLLAPSE_EMOJI_JSON='{collapse}'\r\n"
            f"  REMOVE_EMOJI_JSON = '{remove}'  \r\n")
    return session_at(root, rows + "OUTPUT_TERMS_JSON='{\"代號\":\"青鳥\"}'\r\n"), rows.encode()


def check_body(cfg, *, tables=False):
    assert cfg.discord_table_format is tables
    assert TextNormalizer(cfg).normalize('代號 ' + BODY) == '青鳥 ' + BODY


@pytest.fixture(params=[False, True], ids=['enabled', 'unparseable'])
def upgraded(request, tmp_path, monkeypatch, capsys, caplog):
    monkeypatch.chdir(tmp_path)
    session, rows = old_profile(tmp_path, request.param)
    yield session, rows
    transcript = ''.join(capsys.readouterr()) + caplog.text
    assert 'OLD_' not in transcript


def test_startup_and_organize(upgraded, tmp_path, monkeypatch):
    session, rows = upgraded
    before = session.original
    for keys in (session.fields, HELP, behavior_defaults()):
        assert RETIRED.isdisjoint(keys)
    session.validate()
    assert not session.preview()
    (tmp_path / '.env.example').write_bytes(template_bytes())
    with patch.dict(os.environ, {}, clear=True):
        monkeypatch.setattr(sys, 'argv', ['botmenagerie', 'check'])
        cli.main()
        assert RETIRED <= os.environ.keys()  # Loaded, yet not configuration fields.
        check_body(Config.from_env(root=tmp_path))
    monkeypatch.setattr(sys, 'argv', ['botmenagerie', 'organize-env'])
    cli.main()
    assert session.path.read_bytes() == before
    monkeypatch.setattr(sys, 'argv', ['botmenagerie', 'organize-env', '--apply'])
    cli.main()
    organized = session.path.read_bytes()
    assert rows in organized and organized != before
    cli.main()
    assert session.path.read_bytes() == organized
    backup, = tmp_path.glob('.env.backup-*')
    assert backup.read_bytes() == before
    current = wizard.Session(tmp_path, wizard.mena_profile())
    check_body(Config.from_env(current.document.values(), root=tmp_path))


def test_cli_edit_preview_and_restore(upgraded, tmp_path, monkeypatch, capsys):
    session, rows = upgraded
    before = session.original
    for action in ['check', 'list', 'config-export']:
        assert wizard.main([action]) == 0
        captured = ''.join(capsys.readouterr())
        assert 'OLD_' not in captured and all(k not in captured for k in RETIRED)
    for key in RETIRED:
        monkeypatch.setattr(sys, 'stdin', io.StringIO('true'))
        assert wizard.main(['set', '--key', key, '--stdin-value', '--apply']) == 2
        monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps({key: 'true'})))
        assert wizard.main(['config-import', '--apply']) == 2
    assert session.path.read_bytes() == before
    monkeypatch.setattr(sys, 'stdin', io.StringIO('true'))
    assert wizard.main(['set', '--key', 'DISCORD_TABLE_FORMAT', '--stdin-value', '--apply']) == 0
    saved = session.path.read_bytes()
    assert rows in saved and saved != before
    # Simulate a newer file without the old rows. Restoring them must not
    # expose their values in the backup comparison or change output behavior.
    session.path.write_bytes(saved.replace(rows, b''))
    name, = session.configuration_backups()
    assert wizard.main(['config-backup-preview', '--backup', name]) == 0
    assert wizard.main(['config-restore', '--backup', name, '--apply']) == 0
    current = wizard.Session(tmp_path, wizard.mena_profile())
    assert current.original == before
    check_body(Config.from_env(current.document.values(), root=tmp_path))


def test_terminal_edit_and_restore(upgraded, tmp_path, monkeypatch, capsys):
    session, rows = upgraded
    before = session.original
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: True)
    index = str(list(session.fields).index('DISCORD_TABLE_FORMAT') + 1)
    answers = iter([index, 'true', 'v', 's', 'y', 'q'])
    monkeypatch.setattr('builtins.input', lambda _: next(answers))
    wizard.terminal(session)
    transcript = ''.join(capsys.readouterr())
    assert 'Configuration valid' in transcript and 'Saved' in transcript
    assert 'OLD_' not in transcript and all(k not in transcript for k in RETIRED)
    assert rows in session.path.read_bytes()
    check_body(Config.from_env(session.document.values(), root=tmp_path), tables=True)
    answers = iter(['b', '1', 'y', 'q'])
    wizard.terminal(session)
    assert session.path.read_bytes() == before
    check_body(Config.from_env(session.document.values(), root=tmp_path))
