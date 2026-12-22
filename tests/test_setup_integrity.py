"""Local role and settings integrity across setup and the runtime loader."""
import io
import json
import sys

import pytest

from botmenagerie import cli, setup_wizard as wizard
from botmenagerie.config import Config
from botmenagerie.setup_backups import create_backup
from botmenagerie.setup_i18n import error_message
from botmenagerie.setup_model import EnvDocument, SetupError
from test_setting_states import SEPARATE, session_at


def command(session, action, *args, stdin=''):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(sys, 'stdin', io.StringIO(stdin))
        return wizard.main([action, '--root', str(session.root), *args])


@pytest.mark.parametrize('invalid', ['\ufeff', '\ufeff \r\n', ' \t\ufeff\n\ufeff', ' \n', 'A\0B',
                                     'a' * 65535 + '字'], ids=['bom', 'bom-space', 'embedded-bom',
                                                               'space', 'nul', 'bytes'])
def test_invalid_prompt_never_accepted(tmp_path, invalid, capsys):
    session = session_at(tmp_path)
    path = tmp_path / 'persona.txt'
    original = path.read_bytes()
    assert command(session, 'check') == 0
    with pytest.raises(SetupError):
        session.preview_prompt(invalid)
    for action in ('prompt-edit', 'prompt-draft'):
        for flags in ([], ['--apply']):
            assert command(session, action, *flags, stdin=invalid) == 2
    assert command(session, 'prompt-draft', '--apply', '--activate', stdin=invalid) == 2
    assert path.read_bytes() == original and not (tmp_path / '.env.private').exists()
    payload = invalid.encode()
    path.write_bytes(payload)
    for action in ('check', 'prompt-show', 'prompt-preview'):
        assert command(session, action) == 2
    assert path.read_bytes() == payload
    path.write_bytes(original)
    if len(payload) <= 65536:
        name = create_backup(tmp_path, 'prompt', 'persona.txt', payload).name
        for action in ('prompt-backup-preview', 'prompt-restore'):
            assert command(session, action, '--backup', name) == 2
        assert command(session, 'prompt-restore', '--backup', name, '--apply') == 2
        assert path.read_bytes() == original
        assert len(session.backup_records('prompt')) == 1
    assert session.path.read_bytes() == session.original
    assert not list(tmp_path.glob('.prompt-pending-*'))
    assert 'fake-' not in ''.join(capsys.readouterr())


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
def test_prompt_keeps_bytes_and_renders_only_name(tmp_path, locale, capsys):
    session = session_at(tmp_path, f'UI_LOCALE={locale}\r\nBOT_NAME=Example\r\n')
    path = tmp_path / 'persona.txt'
    original = b'\xef\xbb\xbf' + b'x' * 65531 + b'\r\n'
    path.write_bytes(original)
    assert session.read_prompt().encode() == original
    assert session.preview_prompt(session.read_prompt())
    rules = '{} {{OTHER}} {"item": 1}'
    assert command(session, 'prompt-generate', stdin=json.dumps(dict(role='Helper', rules=rules))) == 0
    draft = capsys.readouterr().out
    assert draft == session.draft(role='Helper', rules=rules)
    assert ('# 角色' if locale == 'zh-TW' else '# Role') in draft
    assert '{{BOT_NAME}}' in draft and rules in draft
    raw = '\ufeff' + draft.replace('\n', '\r\n')
    preview = session.preview_prompt(raw)
    assert command(session, 'prompt-edit', '--apply', stdin=raw) == 0
    assert path.read_bytes() == raw.encode()
    live = Config.from_env(session.document.values(), root=tmp_path)
    assert preview == live.system_prompt
    assert '{{BOT_NAME}}' not in preview and 'Example' in preview and rules in preview
    first, = session.backup_records('prompt')
    assert command(session, 'prompt-restore', '--backup', first.name) == 0
    assert path.read_bytes() == raw.encode()
    assert command(session, 'prompt-restore', '--backup', first.name, '--apply') == 0
    assert path.read_bytes() == original
    undo, = [b for b in session.backup_records('prompt') if b.name != first.name]
    assert command(session, 'prompt-restore', '--backup', undo.name, '--apply') == 0
    assert path.read_bytes() == raw.encode() and session.path.read_bytes() == session.original


@pytest.mark.parametrize('routes', [True, False])
def test_config_import_patch_keeps_omissions(tmp_path, routes, capsys):
    session = session_at(tmp_path, 'MAX_CONCURRENT=2\r\n' + ('' if routes else SEPARATE), routes=routes)
    assert command(session, 'check') == 0
    capsys.readouterr()
    assert command(session, 'config-export') == 0
    export = capsys.readouterr().out
    assert 'fake-' not in export
    assert json.loads(export)['DISCORD_TOKEN'] == json.loads(export)['API_KEY'] == '[set]'
    for data in (export, '{"API_KEY":"[set]"}', '{"DISCORD_TOKEN":"[set]"}',
                 '{"UI_LOCALE":""}', '{"MAX_CONCURRENT":""}', '{"CUSTOM_UNKNOWN":"x"}'):
        for args in ([], ['--apply']):
            assert command(session, 'config-import', *args, stdin=data) == 2
        assert session.path.read_bytes() == session.original and not session.configuration_backups()
    patch = '{"MAX_CONCURRENT":"4"}'
    assert command(session, 'config-import', stdin=patch) == 0
    assert session.path.read_bytes() == session.original
    assert command(session, 'config-import', '--apply', stdin=patch) == 0
    updated = session.path.read_bytes()
    assert updated == session.original.replace(b'MAX_CONCURRENT=2', b"MAX_CONCURRENT='4'")
    values = EnvDocument(updated).values()
    assert values == session.document.values() | {'MAX_CONCURRENT': '4'}
    assert not Config.from_env(values, root=tmp_path).allow_members
    name, = session.configuration_backups()
    assert command(session, 'config-restore', '--backup', name, '--apply') == 0
    assert session.path.read_bytes() == session.original
    assert 'fake-' not in ''.join(capsys.readouterr())


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
def test_setup_recovery_commands(tmp_path, monkeypatch, capsys, locale):
    session = session_at(tmp_path, f'UI_LOCALE={locale}\r\n' + SEPARATE, routes=False)
    with pytest.raises(SetupError) as error:
        session.set('GUILDS_JSON', '[]')
    message = error_message(error.value, locale)
    assert 'botmenagerie migrate-guilds' in message and '--apply' not in message
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, 'argv', ['botmenagerie', 'migrate-guilds'])
    cli.main()
    assert 'no file changed' in capsys.readouterr().out
    with monkeypatch.context() as mp:
        mp.setitem(sys.modules, 'tkinter', None)
        assert command(session, 'gui') == 2
    hint = capsys.readouterr().err
    assert 'python -m botmenagerie.setup_wizard tui' in hint
    assert ('終端機' if locale == 'zh-TW' else 'terminal') in hint
    terminal = io.StringIO('v\np\nv\nq\n')
    monkeypatch.setattr(terminal, 'isatty', lambda: True)
    monkeypatch.setattr(sys, 'stdin', terminal)
    assert wizard.main(['tui']) == 0
    output = capsys.readouterr().out
    assert 'Configuration valid' in output and 'Synthetic test role' in output
    assert 'fake-' not in output
    assert session.path.read_bytes() == session.original and not session.configuration_backups()
