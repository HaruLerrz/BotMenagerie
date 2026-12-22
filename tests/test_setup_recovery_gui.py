"""Windows-capable native setup recovery tests using only synthetic files."""
from unittest.mock import patch

import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.setup_backups import create_backup
from botmenagerie.setup_i18n import text
from botmenagerie.setup_model import SetupError
from test_settings_gui import run_ui


RESTRICTED = '[{"guild_id":1,"channel_ids":[2],"allow_members":false}]'


def document(locale='zh-TW', role='persona.txt', registry=RESTRICTED):
    return (f'UI_LOCALE={locale}\r\nPROMPT_FILE={role}\r\nGUILDS_JSON={registry}\r\n'
            'OWNER_USER_ID=9\r\nMODEL=sample\r\nAPI_KEY=synthetic\r\n'
            'DISCORD_TOKEN=example\r\nCUSTOM_NOTE=保留\r\n').encode()


def setup(root, current, backup):
    (root / 'persona.txt').write_bytes(b'Current role')
    (root / 'other.txt').write_bytes(b'Other role')
    (root / '.env').write_bytes(current)
    create_backup(root, 'env', '.env', backup)
    return wizard.Session(root, wizard.mena_profile())


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def accept_modals(monkeypatch, locale):
    """Drive the real backup browser and confirmation, after Tk takes its grab."""
    import tkinter as tk
    from tkinter import ttk
    original = wizard._gui_wait_modal
    seen = []

    def interact(dialog, parent, focus):
        errors = []

        def ready():
            if dialog.grab_current() is not dialog:
                dialog.after(20, ready)
                return
            try:
                widgets = list(descendants(dialog))
                # The next Save dialog may use the newly restored language.
                active = 'en' if dialog.title() == text('confirm', 'en') else locale

                def button(key):
                    return next(w for w in widgets if isinstance(w, ttk.Button)
                                and w.cget('text') == text(key, active))

                if any(isinstance(w, ttk.Treeview) for w in widgets):
                    proceed = button('backup_continue')
                    assert proceed.instate(['disabled'])
                    button('backup_view_diff').invoke()
                    assert not proceed.instate(['disabled'])
                    view = next(w for w in widgets if isinstance(w, tk.Text))
                    assert 'synthetic' not in view.get('1.0', 'end')
                    seen.append('review')
                    proceed.invoke()
                else:
                    seen.append('confirm')
                    button('yes').invoke()
            except BaseException as exc:
                errors.append(exc)
                dialog.destroy()

        dialog.after(20, ready)
        original(dialog, parent, focus)
        if errors:
            raise errors[0]

    monkeypatch.setattr(wizard, '_gui_wait_modal', interact)
    return seen


def visible(root, widget):
    root.update_idletasks()
    x = widget.winfo_rootx() - root.winfo_rootx()
    y = widget.winfo_rooty() - root.winfo_rooty()
    assert widget.winfo_viewable() and 0 <= x < root.winfo_width() and 0 <= y < root.winfo_height()
    assert y + widget.winfo_height() <= root.winfo_height()


def check_clean_close(root):
    # Let run_ui destroy the real window after the close handler returns.
    with (patch.object(root, 'destroy') as close,
          patch.object(wizard, '_gui_confirm', return_value=False) as discard):
        root.tk.eval(root.protocol('WM_DELETE_WINDOW'))
        discard.assert_not_called()
        close.assert_called_once()


@pytest.mark.parametrize('raw,locale,label', [('EN', 'en', 'English'), ('ZH-tW', 'zh-TW', '繁體中文')])
def test_restore_only_translates_display(tmp_path, monkeypatch, capsys, raw, locale, label):
    restored = document(raw)
    session = setup(tmp_path, document(), restored)

    def exercise(root, widgets, control, button, language, status):
        seen = accept_modals(monkeypatch, 'zh-TW')
        button('restore_env').invoke()
        root.update()
        assert seen == ['review', 'confirm']
        assert session.path.read_bytes() == restored and language.get() == label
        assert not session.changes and not session.preview()
        assert control('UI_LOCALE').get() == raw
        check_clean_close(root)
        control('MODEL').insert('end', '-updated')
        button('validate', locale).invoke()
        assert session.preview() == ('MODEL',)
        button('save', locale).invoke()
        assert session.path.read_bytes() == restored.replace(b'MODEL=sample', b"MODEL='sample-updated'")
        assert not session.changes and not session.preview()
        check_clean_close(root)

    run_ui(monkeypatch, session, exercise, capsys)


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
def test_restored_file_with_rejected_prompt_never_reuses_previous_role(tmp_path, monkeypatch, capsys, locale):
    restored = document(locale, './persona.txt')
    session = setup(tmp_path, document(locale, 'other.txt'), restored)
    wrong = create_backup(tmp_path, 'prompt', 'other.txt', b'Different target')

    def exercise(root, widgets, control, button, language, status):
        import tkinter as tk
        root.geometry('440x360')
        root.update()
        seen = accept_modals(monkeypatch, locale)
        editor = next(w for w in widgets if isinstance(w, tk.Text))
        assert editor.get('1.0', 'end-1c') == 'Other role'
        button('restore_env', locale).invoke()
        root.update()
        assert seen == ['review', 'confirm']
        assert session.path.read_bytes() == restored and session.selected_prompt() == './persona.txt'
        assert ('Configuration restored' if locale == 'en' else '設定已回復') in status()
        assert ('not loaded' if locale == 'en' else '未載入') in status()
        assert 'PROMPT_FILE' in status() and text('reload', locale) in status()
        assert 'Other role' not in status()
        visible(root, control('PROMPT_FILE'))
        visible(root, button('save', locale))
        assert not editor.get('1.0', 'end-1c') and editor.cget('state') == 'disabled'
        assert session._prompt_snapshot is None and session._prompt_selection is None
        for key in ('save_prompt', 'restore_prompt'):
            assert button(key, locale).instate(['disabled'])
            button(key, locale).invoke()
        assert seen == ['review', 'confirm']
        with pytest.raises(SetupError):
            session.save_prompt('wrong', apply=True)
        with pytest.raises(SetupError):
            session.restore_prompt(wrong.name, apply=True)
        check_clean_close(root)
        control('PROMPT_FILE').delete(0, 2)
        button('save', locale).invoke()
        assert session.selected_prompt() == 'persona.txt'
        assert button('save_prompt', locale).instate(['disabled'])
        button('reload', locale).invoke()
        assert status() == text('loaded', locale)
        assert editor.get('1.0', 'end-1c') == 'Current role'
        assert editor.cget('state') == 'normal' and not button('save_prompt', locale).instate(['disabled'])
        with pytest.raises(tk.TclError):
            editor.edit_undo()
        with pytest.raises(SetupError):
            session.restore_prompt(wrong.name, apply=True)
        assert (tmp_path / 'other.txt').read_bytes() == b'Other role'
        assert (tmp_path / 'persona.txt').read_bytes() == b'Current role'
        check_clean_close(root)

    run_ui(monkeypatch, session, exercise, capsys)


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
def test_bad_registry_can_be_recovered_without_clearing_it(tmp_path, monkeypatch, capsys, locale):
    invalid = document(locale, registry='[invalid-synthetic]')
    restored = document(locale)
    session = setup(tmp_path, invalid, restored)

    def exercise(root, widgets, control, button, language, status):
        from tkinter import ttk
        root.geometry('440x360')
        root.update()
        seen = accept_modals(monkeypatch, locale)
        row = control('GUILDS_JSON')
        entry = next(w for w in row.winfo_children() if isinstance(w, ttk.Entry))
        for key in ('validate', 'edit_servers', 'save'):
            button(key, locale).invoke()
            root.update()
            assert 'GUILDS_JSON' in status() and 'invalid-synthetic' not in status()
            assert text('restore_env', locale) in status() and text('edit_servers', locale) not in status()
            assert ('reopen' if locale == 'en' else '重開') in status()
            assert session.path.read_bytes() == invalid and not session.changes and not seen
            assert entry.get() == '[invalid-synthetic]' and entry.instate(['readonly'])
            visible(root, button('restore_env', locale))
        button('restore_env', locale).invoke()
        assert seen == ['review', 'confirm']
        assert session.path.read_bytes() == restored and entry.get() == RESTRICTED
        assert any((tmp_path / name).read_bytes() == invalid for name in session.configuration_backups())
        assert not session.guild_entries()[0]['allow_members']
        assert not session.preview()
        button('validate', locale).invoke()
        assert status() == text('valid', locale)
        check_clean_close(root)

    run_ui(monkeypatch, session, exercise, capsys)


@pytest.mark.parametrize('locale', ['zh-TW', 'en'])
def test_invalid_role_keeps_editor_and_original(tmp_path, monkeypatch, capsys, locale):
    session = setup(tmp_path, document(locale), document(locale))
    path = tmp_path / 'persona.txt'

    def exercise(root, widgets, control, button, language, status):
        import tkinter as tk
        editor = next(w for w in widgets if isinstance(w, tk.Text))
        invalid = '\ufeff \n'
        editor.delete('1.0', 'end')
        editor.insert('1.0', invalid)
        with patch.object(wizard, '_gui_confirm', return_value=False) as confirm:
            for key in ('preview', 'save_prompt', 'export'):
                button(key, locale).invoke()
                root.update()
                assert '64 KiB' in status()
                assert editor.get('1.0', 'end-1c') == invalid
                assert path.read_bytes() == b'Current role'
                assert not session.backup_records('prompt')
            confirm.assert_not_called()
        editor.delete('1.0', 'end')
        corrected = session.draft(role='Helper')
        editor.insert('1.0', corrected)
        with patch.object(wizard, '_gui_confirm', return_value=True) as confirm:
            button('save_prompt', locale).invoke()
            confirm.assert_called_once()
        assert path.read_bytes() == corrected.encode()
        assert len(session.backup_records('prompt')) == 1
        check_clean_close(root)

    run_ui(monkeypatch, session, exercise, capsys)


@pytest.mark.parametrize('locale', ['en', 'zh-TW'])
def test_native_restore_of_verified_role_over_bom_only_file(tmp_path, monkeypatch, capsys, locale):
    tk = pytest.importorskip('tkinter')

    session = setup(tmp_path, document(locale), document(locale))
    target = tmp_path / 'persona.txt'
    original = target.read_bytes()
    create_backup(tmp_path, 'prompt', target.name, original)
    target.write_bytes(b'\xef\xbb\xbf \r\n')

    def exercise(root, widgets, control, button, language, status):
        editor = next(w for w in widgets if isinstance(w, tk.Text))
        assert not editor.get('1.0', 'end-1c')
        seen = accept_modals(monkeypatch, locale)
        button('restore_prompt', locale).invoke()
        root.update()
        assert seen == ['review', 'confirm']
        assert target.read_bytes() == original
        assert editor.get('1.0', 'end-1c') == original.decode()
        assert session.read_prompt() == original.decode()
        session.validate()
        check_clean_close(root)

    run_ui(monkeypatch, session, exercise, capsys)
