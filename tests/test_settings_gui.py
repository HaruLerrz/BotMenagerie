"""Native Tk controls on a synthetic file. No real input, network or user data."""
import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.setup_i18n import text


def run_ui(monkeypatch, session, exercise, capsys):
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk
    from tk_support import open_window

    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from walk(child)

    results = []

    class Controlled(tk.Tk):
        def __init__(self):
            super().__init__()
            self.after(180, self.run_case)
            self.timeout = self.after(8000, self.destroy)

        def report_callback_exception(self, exc, error, tb):
            results.append(error)

        def run_case(self):
            try:
                widgets = list(walk(self))

                def button(key, lang='zh-TW'):
                    return next(w for w in widgets if isinstance(w, ttk.Button)
                                and w.cget('text') == text(key, lang))

                def control(key):
                    label = next(w for w in widgets if isinstance(w, ttk.Label) and w.cget('text') == key)
                    siblings = label.master.winfo_children()
                    return siblings[siblings.index(label) + 1]

                def status():
                    return next(self.getvar(str(w.cget('textvariable'))) for w in widgets
                                if isinstance(w, ttk.Label) and w.cget('textvariable'))

                language = next(w for w in widgets if isinstance(w, ttk.Combobox)
                                and tuple(w['values']) == ('繁體中文', 'English'))
                exercise(self, widgets, control, button, language, status)
                results.append(None)
            except BaseException as exc:
                results.append(exc)
            finally:
                self.after_cancel(self.timeout)
                self.destroy()

    window = open_window(tk, Controlled, capture=capsys)
    monkeypatch.setattr(tk, 'Tk', lambda: window)
    wizard.desktop(session)
    for exc in results:
        if exc is not None:
            raise exc
    assert results == [None]


def profile(tmp_path):
    (tmp_path / 'persona.txt').write_bytes(b'Test role\r\n')
    payload = (b'OWNER_USER_ID=9\r\nMODEL=sample\r\nAPI_KEY=synthetic\r\n'
               b'DISCORD_TOKEN=example\r\nGUILDS_JSON=[{"guild_id":1,"channel_ids":[2]}]\r\n')
    (tmp_path / '.env').write_bytes(payload)
    return wizard.Session(tmp_path, wizard.mena_profile())


def test_small_window_keyboard_validation_and_live_state(tmp_path, monkeypatch, capsys):
    session = profile(tmp_path)
    before = session.original

    def exercise(root, widgets, control, button, language, status):
        from tkinter import ttk

        def state(key):
            ctl = control(key)
            siblings = ctl.master.winfo_children()
            return siblings[siblings.index(ctl) + 1].cget('text')

        root.geometry('440x360')
        root.update()
        assert root.winfo_width() == 440 and root.winfo_height() == 360
        assert control('DISCORD_TOKEN').cget('show') == '*'
        assert control('PUBLIC_DEFAULT').get() == 'true'
        assert '使用預設' in state('PUBLIC_DEFAULT')
        assert 'MESSAGE_CONTENT_INTENT' in state('REPLY_TO_BOT_ENABLED')
        assert not session.preview()
        control('MESSAGE_CONTENT_INTENT').set('true')
        root.update()
        assert '未儲存' in state('MESSAGE_CONTENT_INTENT')
        assert 'MESSAGE_CONTENT_INTENT' not in state('REPLY_TO_BOT_ENABLED')
        control('MESSAGE_CONTENT_INTENT').set('false')
        control('BOT_NAME').insert('end', ' 保留')
        limit = control('MAX_CONCURRENT')
        limit.delete(0, 'end')
        limit.insert(0, '99')
        # Simulate activating Validate from the keyboard, then check focus actually moves.
        button('validate').focus_force()
        root.update()
        assert root.focus_get() == button('validate')
        button('validate').invoke()
        root.update()
        assert 'MAX_CONCURRENT' in status() and '整數' in status()
        assert limit.winfo_viewable() and root.focus_get() == limit
        canvas = limit.master.master
        offset = limit.winfo_rooty() - canvas.winfo_rooty()
        assert 0 <= offset <= canvas.winfo_height() - limit.winfo_height()
        limit.event_generate('<Tab>')
        root.update()
        assert root.focus_get() == control('COOLDOWN_SECONDS')
        language.set('English')
        language.event_generate('<<ComboboxSelected>>')
        button('save', 'en').invoke()
        root.update()
        assert 'integer' in status() and 'MAX_CONCURRENT' in status()
        assert 'default' in state('PUBLIC_DEFAULT') and 'unsaved' in state('BOT_NAME')
        assert limit.get() == '99' and control('BOT_NAME').get().endswith(' 保留')
        assert session.path.read_bytes() == before
        for action in ['restore_env', 'save', 'validate']:
            w = button(action, 'en')
            assert w.winfo_viewable() and w.winfo_width() >= w.winfo_reqwidth()
        book = next(w for w in widgets if isinstance(w, ttk.Notebook))
        assert book.winfo_height() >= 96
        limit.delete(0, 'end')
        limit.insert(0, '5')
        button('validate', 'en').invoke()
        assert status() == text('valid', 'en')
        assert set(session.preview()) == {'MAX_CONCURRENT', 'BOT_NAME', 'UI_LOCALE'}
        assert session.path.read_bytes() == before

    run_ui(monkeypatch, session, exercise, capsys)


def test_gui_draft_language_and_rejected_overwrite(tmp_path, monkeypatch, capsys):
    session = profile(tmp_path)
    session.set('UI_LOCALE', 'en')
    session.save(apply=True)
    original = session.path.read_bytes()
    answer = iter([False, True, True])
    monkeypatch.setattr(wizard, '_gui_confirm', lambda *_: next(answer))

    def exercise(root, widgets, control, button, language, status):
        import tkinter as tk
        from tkinter import ttk
        book = next(w for w in widgets if isinstance(w, ttk.Notebook))
        book.select(len(book.tabs()) - 1)
        root.update()
        editor = next(w for w in widgets if isinstance(w, tk.Text))
        editor.insert('end', 'Keep this draft')
        button('draft', 'en').invoke()
        assert editor.get('1.0', 'end-1c').endswith('Keep this draft')
        button('draft', 'en').invoke()
        draft = editor.get('1.0', 'end-1c')
        assert draft == session.draft() and 'Your official name' in draft
        language.set('繁體中文')
        language.event_generate('<<ComboboxSelected>>')
        assert editor.get('1.0', 'end-1c') == draft
        button('draft').invoke()
        assert editor.get('1.0', 'end-1c') == session.draft()
        assert '你的正式名稱' in session.draft()
        assert session.path.read_bytes() == original and not session.backup_records('prompt')
        assert (tmp_path / 'persona.txt').read_bytes() == b'Test role\r\n'

    run_ui(monkeypatch, session, exercise, capsys)


@pytest.mark.parametrize('invalid', [False, True])
def test_retired_options_stay_inert_after_gui_save_and_restore(tmp_path, monkeypatch, capsys, invalid):
    from botmenagerie.config import Config
    from test_retired_output_settings import RETIRED, check_body, old_profile

    session, rows = old_profile(tmp_path, invalid)
    before = session.original
    monkeypatch.setattr(wizard, '_gui_confirm', lambda *_: True)
    monkeypatch.setattr(wizard, '_gui_backup_choice', lambda *a, **kw: session.configuration_backups()[0])

    def exercise(root, widgets, control, button, language, status):
        from tkinter import ttk

        def check_controls():
            labels = [str(w.cget('text')) for w in widgets if isinstance(w, ttk.Label)]
            values = [w.get() for w in widgets if isinstance(w, ttk.Entry)]
            assert RETIRED.isdisjoint(labels)
            assert all('OLD_' not in value for value in labels + values + [status()])

        check_controls()
        control('DISCORD_TABLE_FORMAT').set('true')
        button('validate').invoke()
        assert status() == text('valid') and session.path.read_bytes() == before
        button('save').invoke()
        assert status() == text('saved') and rows in session.path.read_bytes()
        check_body(Config.from_env(session.document.values(), root=tmp_path), tables=True)
        button('restore_env').invoke()
        assert session.path.read_bytes() == before
        assert control('DISCORD_TABLE_FORMAT').get() == 'false'
        check_controls()
        check_body(Config.from_env(session.document.values(), root=tmp_path))

    run_ui(monkeypatch, session, exercise, capsys)
