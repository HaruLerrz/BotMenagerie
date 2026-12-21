"""Synthetic backup review contracts shared by GUI, TUI and CLI."""
import io
import json
from contextlib import redirect_stdout
from unittest.mock import patch

import pytest

from botmenagerie.setup_backups import create_backup
from botmenagerie.setup_model import SetupError
from botmenagerie.setup_wizard import Profile, Session, main, terminal_restore


def profile():
    return Profile('# ── 01 | Identity ──\nFLAG=true\nTOKEN=placeholder\nPROMPT_FILE=persona.txt\n'.encode('utf-8'),
                   lambda values, root: None, frozenset({'TOKEN'}))


def prepare(root):
    (root / '.env').write_bytes(b'FLAG=true\nTOKEN=current-private\nPROMPT_FILE=persona.txt\nCUSTOM_REMOVE=removed-private\n')
    (root / 'persona.txt').write_bytes(b'current synthetic prompt\n')
    return Session(root, profile())


def test_default_five_only_current_target_and_show_all_preserves_legacy(tmp_path):
    session = prepare(tmp_path)
    names = [create_backup(tmp_path, 'prompt', 'persona.txt', f'version {n}'.encode(), reason='save').name
             for n in range(7)]
    other = create_backup(tmp_path, 'prompt', 'other.txt', b'other version', reason='save')
    legacy = other.parent / 'prompt-backup-legacy.txt'
    legacy.write_bytes(b'unknown source')
    recent = session.backup_records('prompt')
    assert len(recent) == 5
    assert [r.name for r in recent] == names[-1:-6:-1]
    assert all(r.target == 'persona.txt' and r.verified for r in recent)
    complete = session.backup_records('prompt', include_all=True)
    assert len(complete) == 9
    assert next(r for r in complete if r.name == legacy.name).created_at is None
    assert legacy.exists() and other.exists()


def test_env_preview_only_keys_including_unknown_secrets_and_no_writes(tmp_path):
    session = prepare(tmp_path)
    backup = create_backup(tmp_path, 'env', '.env',
        b'FLAG=false\nTOKEN=prior-private\nPROMPT_FILE=persona.txt\nCUSTOM_ADD=added-private\n', reason='save')
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    preview = session.backup_preview('env', backup.name)
    assert preview['changes'] == {'added': ('CUSTOM_ADD',), 'modified': ('FLAG', 'TOKEN'), 'removed': ('CUSTOM_REMOVE',)}
    assert preview['restorable']
    rendered = str({k: v for k, v in preview.items() if k != 'record'})
    for secret in ('current-private', 'prior-private', 'removed-private', 'added-private'):
        assert secret not in rendered
    assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before


@pytest.mark.parametrize('kind', ['env', 'prompt'])
def test_changed_current_after_preview_is_refused(tmp_path, kind):
    session = prepare(tmp_path)
    target = '.env' if kind == 'env' else 'persona.txt'
    payload = b'FLAG=false\nPROMPT_FILE=persona.txt\n' if kind == 'env' else b'previous synthetic prompt\n'
    backup = create_backup(tmp_path, kind, target, payload, reason='save')
    session.backup_preview(kind, backup.name)
    changed = b'FLAG=true\nPROMPT_FILE=persona.txt\n# external edit\n' if kind == 'env' else b'external prompt edit\n'
    (tmp_path / target).write_bytes(changed)
    restore = session.restore_configuration if kind == 'env' else session.restore_prompt
    with pytest.raises(SetupError, match='changed since preview'):
        restore(backup.name, apply=True)
    assert (tmp_path / target).read_bytes() == changed


def test_changed_selected_backup_is_refused_without_writing(tmp_path):
    session = prepare(tmp_path)
    backup = create_backup(tmp_path, 'prompt', 'persona.txt', b'previous synthetic prompt\n', reason='save')
    session.backup_preview('prompt', backup.name)
    backup.write_bytes(b'changed backup')
    with pytest.raises(SetupError, match='invalid'):
        session.restore_prompt(backup.name, apply=True)
    assert (tmp_path / 'persona.txt').read_bytes() == b'current synthetic prompt\n'


def test_legacy_and_other_target_preview_does_not_authorize_restore(tmp_path):
    session = prepare(tmp_path)
    other = create_backup(tmp_path, 'prompt', 'other.txt', b'other synthetic prompt', reason='save')
    legacy = other.parent / 'prompt-backup-legacy.txt'
    legacy.write_bytes(b'legacy synthetic prompt')
    for backup, problem in ((other, 'different target'), (legacy, 'unverified')):
        preview = session.backup_preview('prompt', backup.name)
        assert not preview['restorable'] and problem in preview['problem']
        with pytest.raises(SetupError, match=problem):
            session.restore_prompt(backup.name, apply=True)
    assert (tmp_path / 'persona.txt').read_bytes() == b'current synthetic prompt\n'


@pytest.mark.parametrize('kind', ['env', 'prompt'])
def test_restore_preserves_current_version_for_undo(tmp_path, kind):
    session = prepare(tmp_path)
    target = '.env' if kind == 'env' else 'persona.txt'
    current = (tmp_path / target).read_bytes()
    payload = b'FLAG=false\nPROMPT_FILE=persona.txt\n' if kind == 'env' else b'previous synthetic prompt\n'
    selected = create_backup(tmp_path, kind, target, payload, reason='save')
    session.backup_preview(kind, selected.name)
    restore = session.restore_configuration if kind == 'env' else session.restore_prompt
    undo = restore(selected.name, apply=True)
    assert (tmp_path / target).read_bytes() == payload
    assert (undo if undo.is_absolute() else tmp_path / undo).read_bytes() == current
    assert next(r for r in session.backup_records(kind) if r.name == undo.name).reason == 'restore'
    session.backup_preview(kind, undo.name)
    restore(undo.name, apply=True)
    assert (tmp_path / target).read_bytes() == current


def test_cli_names_contract_metadata_and_explicit_prompt_diff(tmp_path, capsys):
    prepare(tmp_path)
    env = create_backup(tmp_path, 'env', '.env', b'FLAG=false\nTOKEN=prior-private\nPROMPT_FILE=persona.txt\n', reason='save')
    prompt = create_backup(tmp_path, 'prompt', 'persona.txt', b'previous synthetic prompt\n', reason='save')
    root = ['--root', str(tmp_path)]
    assert main(['config-backups', *root], profile=profile()) == 0
    assert capsys.readouterr().out == env.name + '\n'
    assert main(['config-backups', '--details', *root], profile=profile()) == 0
    record = json.loads(capsys.readouterr().out)
    assert record['target'] == '.env' and record['timestamp_source'] == 'application_utc'
    for action, backup in (('config-backup-preview', env), ('prompt-backups', prompt), ('prompt-restore', prompt)):
        assert main([action, '--backup', backup.name, *root], profile=profile()) == 0
        out = capsys.readouterr().out
        assert 'prior-private' not in out and 'current-private' not in out
        assert 'previous synthetic prompt' not in out and 'current synthetic prompt' not in out
    assert main(['prompt-backup-preview', '--backup', prompt.name, *root], profile=profile()) == 0
    out = capsys.readouterr().out
    assert '-current synthetic prompt' in out and '+previous synthetic prompt' in out
    assert (tmp_path / 'persona.txt').read_bytes() == b'current synthetic prompt\n'


def test_cli_default_five_and_all_use_same_inventory(tmp_path, capsys):
    session = prepare(tmp_path)
    for n in range(7):
        create_backup(tmp_path, 'env', '.env', f'FLAG=true\n# version {n}\n'.encode(), reason='save')
    legacy = tmp_path / '.env.setup-backup-legacy'
    legacy.write_bytes(b'FLAG=false\n')
    assert main(['config-backups', '--root', str(tmp_path)], profile=profile()) == 0
    assert capsys.readouterr().out.splitlines() == [r.name for r in session.backup_records('env')]
    assert main(['config-backups', '--all', '--root', str(tmp_path)], profile=profile()) == 0
    assert capsys.readouterr().out.splitlines() == [r.name for r in session.backup_records('env', include_all=True)]


def test_tui_prompt_requires_local_diff_and_confirmation(tmp_path):
    session = prepare(tmp_path)
    backup = create_backup(tmp_path, 'prompt', 'persona.txt', b'previous synthetic prompt\n', reason='save')
    for responses in ([backup.name, 'n'], [backup.name, 'y', 'n']):
        with patch('builtins.input', side_effect=responses), redirect_stdout(io.StringIO()):
            terminal_restore(session, 'prompt')
        assert (tmp_path / 'persona.txt').read_bytes() == b'current synthetic prompt\n'
    with patch('builtins.input', side_effect=[backup.name, 'y', 'y']), redirect_stdout(io.StringIO()):
        terminal_restore(session, 'prompt')
    assert (tmp_path / 'persona.txt').read_bytes() == b'previous synthetic prompt\n'


@pytest.mark.parametrize('kind,locale', [('prompt', 'en'), ('env', 'zh-TW')])
def test_native_backup_browser_review_states_small_window_and_cancel(tmp_path, kind, locale, capsys):
    tk = pytest.importorskip('tkinter')
    from tkinter import ttk
    from botmenagerie.setup_i18n import text
    from botmenagerie.setup_wizard import _gui_backup_browser
    from tk_support import open_window
    window = open_window(tk, capture=capsys)
    window.geometry('600x480+100+100')
    window.update()
    session = prepare(tmp_path)
    target = '.env' if kind == 'env' else 'persona.txt'
    payload = b'FLAG=false\nTOKEN=prior-private\nPROMPT_FILE=persona.txt\n' if kind == 'env' else b'previous synthetic prompt\n'
    for _ in range(7):
        create_backup(tmp_path, kind, target, payload, reason='save')
    directory = tmp_path if kind == 'env' else tmp_path / '.env.private/prompt-backups'
    legacy = directory / ('.env.setup-backup-legacy' if kind == 'env' else 'prompt-backup-legacy.txt')
    legacy.write_bytes(payload)
    if kind == 'prompt':
        create_backup(tmp_path, kind, 'other.txt', b'other synthetic prompt', reason='save')
    invalid = create_backup(tmp_path, kind, target, payload, reason='save')
    invalid.write_bytes(b'invalid content')
    failures, selected = [], []
    def descendants(parent):
        return [child for direct in parent.winfo_children() for child in [direct, *descendants(direct)]]
    def exercise():
        dialog = None
        try:
            dialog = next(w for w in window.winfo_children() if isinstance(w, tk.Toplevel))
            dialog.geometry('560x480')
            dialog.update()
            widgets = descendants(dialog)
            tree = next(w for w in widgets if isinstance(w, ttk.Treeview))
            button = lambda key: next(w for w in widgets if isinstance(w, ttk.Button) and w.cget('text') == text(key, locale))
            view = next(w for w in widgets if isinstance(w, tk.Text))
            restore = button('backup_continue')
            assert len(tree.get_children()) == 5 and restore.instate(['disabled'])
            button('backup_view_diff').invoke()
            assert not restore.instate(['disabled'])
            content = view.get('1.0', 'end')
            if kind == 'env':
                assert 'TOKEN' in content and 'prior-private' not in content and 'current-private' not in content
            else:
                assert '+previous synthetic prompt' in content
            more = next(w for w in widgets if isinstance(w, ttk.Checkbutton))
            more.invoke()
            dialog.update()
            assert len(tree.get_children()) == (10 if kind == 'prompt' else 9)
            assert restore.instate(['disabled']) and not view.get('1.0', 'end').strip()
            states = [tree.item(item, 'values')[-1] for item in tree.get_children()]
            assert text('backup_invalid', locale) in states and text('backup_unverified', locale) in states
            if kind == 'prompt':
                assert text('backup_other_target', locale) in states
            for state in ('backup_unverified', 'backup_invalid') + (('backup_other_target',) if kind == 'prompt' else ()):
                ident = next(item for item in tree.get_children() if tree.item(item, 'values')[-1] == text(state, locale))
                tree.selection_set(ident)
                dialog.update()
                button('backup_view_diff').invoke()
                assert restore.instate(['disabled'])
            valid = next(item for item in tree.get_children() if tree.item(item, 'values')[-1] == text('backup_verified', locale))
            tree.selection_set(valid)
            dialog.update()
            assert restore.instate(['disabled'])
            button('backup_view_diff').invoke()
            assert not restore.instate(['disabled'])
            assert restore.winfo_rooty() + restore.winfo_height() <= dialog.winfo_rooty() + dialog.winfo_height()
            restore.invoke()
            selected.append(True)
        except BaseException as exc:
            failures.append(repr(exc))
            if dialog is not None and dialog.winfo_exists():
                dialog.destroy()
    window.after(120, exercise)
    timeout = window.after(5000, lambda: [w.destroy() for w in window.winfo_children() if isinstance(w, tk.Toplevel)])
    try:
        result = _gui_backup_browser(window, 'Synthetic backup review', session, kind, locale)
        assert not failures and selected == [True] and result
        # Invoke the native close protocol without depending on OS activation.
        # The Escape binding is checked here; an actual keypress is device QA.
        def cancel_window():
            dialog = next(w for w in window.winfo_children() if isinstance(w, tk.Toplevel))
            assert dialog.bind('<Escape>')
            dialog.tk.call(dialog.protocol('WM_DELETE_WINDOW'))
            if dialog.winfo_exists():
                failures.append('Window close did not cancel the chooser')
                dialog.destroy()
        window.after(150, cancel_window)
        assert _gui_backup_browser(window, 'Synthetic cancel', session, kind, locale) is None
        assert not failures
        assert (tmp_path / 'persona.txt').read_bytes() == b'current synthetic prompt\n'
        assert b'current-private' in (tmp_path / '.env').read_bytes()
    finally:
        window.after_cancel(timeout)
        window.destroy()
