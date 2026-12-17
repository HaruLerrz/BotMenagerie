"""Desktop locale, real Tk state preservation and Prompt rollback contracts."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from botmenagerie.setup_i18n import HELP, SECTIONS, STRINGS, error_message, field_help, text
from botmenagerie.setup_wizard import Profile, Session, desktop, mena_profile


class LocaleResourcesTests(unittest.TestCase):
    def test_all_formal_mena_fields_and_categories_have_both_languages(self):
        fields = mena_profile().fields()
        self.assertEqual(len(fields), 78)
        self.assertFalse({f.key for f in fields} - HELP.keys())
        self.assertFalse({f.section for f in fields} - SECTIONS.keys())
        for field in fields:
            for locale in ('zh-TW', 'en'):
                self.assertTrue(field_help(field, locale))
        for pair in STRINGS.values():
            self.assertEqual(len(pair), 2)
            self.assertTrue(all(pair))

    def test_unknown_errors_are_sanitized_and_known_errors_are_localized(self):
        self.assertIn('Prompt 已在外部變更', error_message('Prompt changed since it was opened'))
        self.assertEqual(error_message('private-input-value'), text('error'))
        self.assertNotIn('private-input-value', error_message('private-input-value', 'en'))


class NativeLocaleTests(unittest.TestCase):
    def run_desktop(self, session, exercise):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest('Tkinter unavailable')
        try:
            old = tk.Tk
            probe = old()
            probe.withdraw()
            probe.destroy()
        except (tk.TclError, RuntimeError):
            self.skipTest('Native Tk display unavailable; use xvfb-run on Linux')
        result = []
        class ControlledTk(old):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.after(100, self.exercise)
                self.after(5000, self.destroy)
            def exercise(self):
                try:
                    exercise(self)
                    result.append('PASS')
                except BaseException as exc:
                    result.append(repr(exc))
                finally:
                    if self.winfo_exists():
                        self.destroy()
        with patch.object(tk, 'Tk', ControlledTk):
            desktop(session)
        self.assertEqual(result, ['PASS'])

    def test_switch_save_prompt_restore_and_reopen_keep_canonical_state(self):
        import tkinter as tk
        from tkinter import ttk
        from tkinter import font as tkfont
        def descendants(widget):
            children = widget.winfo_children()
            return children + [item for child in children for item in descendants(child)]
        def button(root, name):
            return next(w for w in descendants(root) if isinstance(w, ttk.Button) and w.cget('text') == name)
        raw = '# ── 01 | Discord identity and primary guild ──\nBOT_NAME=Example\nUI_LOCALE=zh-TW\nALT_TOKEN=fake-value\nPROMPT_FILE=persona.txt\n'
        profile = Profile(raw.encode('utf-8'), lambda v, r: None, frozenset({'ALT_TOKEN'}))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = '原始 Prompt\r\n{{BOT_NAME}}\r\n'
            (root / 'persona.txt').write_bytes(original.encode('utf-8'))
            (root / 'other.txt').write_bytes(b'Other synthetic prompt\r\n')
            session = Session(root, profile)
            def exercise(window):
                self.assertEqual(window.title(), 'BotMenagerie｜機器人設定')
                language = next(w for w in descendants(window) if isinstance(w, ttk.Combobox) and tuple(w['values']) == ('繁體中文', 'English'))
                secret = next(w for w in descendants(window) if isinstance(w, ttk.Entry) and w.cget('show') == '*')
                self.assertEqual(secret.get(), 'fake-value')
                editor = next(w for w in descendants(window) if isinstance(w, tk.Text))
                self.assertEqual(editor.get('1.0', 'end-1c'), original)
                name_entry = next(w for w in descendants(window) if type(w) is ttk.Entry and w.get() == 'Example')
                name_entry.delete(0, 'end')
                name_entry.insert(0, '新名稱')
                editor.delete('1.0', 'end')
                editor.insert('1.0', '尚未儲存的編輯')
                language.set('English')
                language.event_generate('<<ComboboxSelected>>')
                self.assertEqual(window.title(), 'BotMenagerie | Bot settings')
                self.assertEqual(name_entry.get(), '新名稱')
                self.assertEqual(editor.get('1.0', 'end-1c'), '尚未儲存的編輯')
                response_label = next(w for w in descendants(window)
                                      if isinstance(w, ttk.Label) and w.cget('text') == 'Response language')
                label_font = tkfont.Font(font=response_label.cget('font') or 'TkDefaultFont')
                self.assertGreaterEqual(response_label.winfo_reqwidth(), label_font.measure('Response language'))
                self.assertFalse((root / '.env').exists())
                button(window, 'Save').invoke()
                self.assertEqual(Session(root, profile).value('UI_LOCALE'), 'en')
                # A rejected close keeps unsaved Prompt edits and the visible window.
                with patch('botmenagerie.setup_wizard._gui_confirm', return_value=False) as rejected:
                    window.tk.eval(window.protocol('WM_DELETE_WINDOW'))
                self.assertTrue(window.winfo_exists())
                self.assertIn('Discard unsaved', rejected.call_args.args[2])
                button(window, 'Save + backup').invoke()
                self.assertEqual((root / 'persona.txt').read_bytes(), '尚未儲存的編輯'.encode('utf-8'))
                backups = list((root / '.env.private/prompt-backups').glob('prompt-backup-*.txt'))
                self.assertEqual(len(backups), 1)
                self.assertEqual(backups[0].read_bytes(), original.encode('utf-8'))
                # A pending path selection must refuse restoration, rather than
                # silently restoring the previously selected runtime file.
                prompt_entry = next(w for w in descendants(window) if type(w) is ttk.Entry and w.get() == 'persona.txt')
                prompt_entry.delete(0, 'end')
                prompt_entry.insert(0, 'other.txt')
                with patch('botmenagerie.setup_wizard._gui_backup_choice', return_value=backups[0].name):
                    button(window, 'Restore Prompt').invoke()
                self.assertEqual((root / 'persona.txt').read_bytes(), '尚未儲存的編輯'.encode('utf-8'))
                self.assertEqual((root / 'other.txt').read_bytes(), b'Other synthetic prompt\r\n')
                self.assertEqual(len(list((root / '.env.private/prompt-backups').glob('prompt-backup-*.txt'))), 1)
                prompt_entry.delete(0, 'end')
                prompt_entry.insert(0, 'persona.txt')
                with patch('botmenagerie.setup_wizard._gui_backup_choice', return_value=backups[0].name):
                    button(window, 'Restore Prompt').invoke()
                self.assertEqual((root / 'persona.txt').read_bytes(), original.encode('utf-8'))
                button(window, 'Preview').invoke()
                preview = next(w for w in descendants(window) if isinstance(w, tk.Toplevel))
                preview.destroy()
                child = tk.Toplevel(window)
                child_hint = ttk.Label(child, text='Child dialog hint', wraplength=180)
                child_hint.pack()
                window.geometry('520x400')
                window.update()
                self.assertEqual(int(child_hint.cget('wraplength')), 180)
                child.destroy()
                canonical_locale = next(w for w in descendants(window) if isinstance(w, ttk.Combobox) and tuple(w['values']) == ('zh-TW', 'en'))
                canonical_locale.set('zh-TW')
                canonical_locale.event_generate('<<ComboboxSelected>>')
                self.assertEqual(window.title(), 'BotMenagerie｜機器人設定')
                button(window, '儲存').invoke()
                self.assertEqual(Session(root, profile).value('UI_LOCALE'), 'zh-TW')
                # Restoring an English configuration updates the visible locale,
                # without leaving a spurious same-value UI_LOCALE edit behind.
                names = session.configuration_backups()
                self.assertEqual(len(names), 1)
                with patch('botmenagerie.setup_wizard._gui_backup_choice', return_value=names[0]):
                    button(window, '回復 .env').invoke()
                self.assertEqual(window.title(), 'BotMenagerie | Bot settings')
                self.assertFalse(session.preview())
                self.assertFalse(session.changes)
                canonical_locale.set('zh-TW')
                canonical_locale.event_generate('<<ComboboxSelected>>')
                button(window, '儲存').invoke()
            with patch('botmenagerie.setup_wizard._gui_confirm', return_value=True):
                self.run_desktop(session, exercise)
            self.run_desktop(Session(root, profile), lambda window: self.assertEqual(window.title(), 'BotMenagerie｜機器人設定'))

    def test_real_modals_are_centered_bounded_focused_and_not_duplicated(self):
        import tkinter as tk
        import time
        from tkinter import ttk
        from botmenagerie.setup_wizard import _gui_confirm, _gui_backup_choice
        raw = '# ── 01 | Discord identity and primary guild ──\nBOT_NAME=Example\n'
        profile = Profile(raw.encode('utf-8'), lambda v, r: None, frozenset())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'persona.txt').write_bytes(b'Unchanged synthetic prompt\r\n')
            session = Session(root, profile)
            def exercise(window):
                window.geometry('500x420+320+220')
                window.update()
                checks = []
                def inspect_when_ready(inspector):
                    deadline = time.monotonic() + 2
                    def poll():
                        dialogs = [w for w in window.winfo_children() if isinstance(w, tk.Toplevel)]
                        dialog = dialogs[0] if len(dialogs) == 1 else None
                        focused = dialog.focus_get() if dialog is not None else None
                        # Windows transfers focus asynchronously after mapping.
                        # Readiness accepts any child, so a wrong target still
                        # fails the unchanged Cancel/Combobox assertion below.
                        ready = (dialog is not None and dialog.winfo_viewable()
                                 and dialog.grab_current() is dialog
                                 and focused is not None and focused is not dialog
                                 and focused.winfo_toplevel() is dialog)
                        if ready or time.monotonic() >= deadline:
                            window.after_idle(inspector)
                        else:
                            window.after(10, poll)
                    window.after_idle(poll)
                def inspect_confirmation():
                    try:
                        dialogs = [w for w in window.winfo_children() if isinstance(w, tk.Toplevel)]
                        self.assertEqual(len(dialogs), 1)
                        dialog = dialogs[0]
                        buttons = [w for row in dialog.winfo_children() for w in row.winfo_children()
                                   if isinstance(w, ttk.Button)]
                        cancel = next(w for w in buttons if w.cget('text') == '取消')
                        self.assertEqual(dialog.focus_lastfor(), cancel)
                        self.assertLessEqual(abs(dialog.winfo_x() - (window.winfo_rootx() +
                            (window.winfo_width() - dialog.winfo_width()) // 2)), 2)
                        self.assertLessEqual(abs(dialog.winfo_y() - (window.winfo_rooty() +
                            (window.winfo_height() - dialog.winfo_height()) // 2)), 2)
                        self.assertFalse(_gui_confirm(window, '確認', 'Duplicate request', 'zh-TW'))
                        self.assertEqual(len([w for w in window.winfo_children() if isinstance(w, tk.Toplevel)]), 1)
                        cancel.invoke()
                        checks.append('confirmation')
                    except BaseException as exc:
                        checks.append(repr(exc))
                        for w in window.winfo_children():
                            if isinstance(w, tk.Toplevel):
                                w.destroy()
                inspect_when_ready(inspect_confirmation)
                self.assertFalse(_gui_confirm(window, '確認', '是否捨棄尚未儲存的編輯？', 'zh-TW'))
                self.assertEqual(checks, ['confirmation'])
                # An off-screen parent must not put its backup selector off screen.
                window.geometry(f'500x420+{window.winfo_screenwidth() - 80}+{window.winfo_screenheight() - 80}')
                window.update()
                def inspect_choice():
                    try:
                        dialog = next(w for w in window.winfo_children() if isinstance(w, tk.Toplevel))
                        combo = next(w for w in dialog.winfo_children() if isinstance(w, ttk.Combobox))
                        self.assertEqual(dialog.focus_lastfor(), combo)
                        self.assertGreaterEqual(dialog.winfo_x(), window.winfo_vrootx())
                        self.assertGreaterEqual(dialog.winfo_y(), window.winfo_vrooty())
                        self.assertLessEqual(dialog.winfo_x() + dialog.winfo_width(), window.winfo_vrootx() + window.winfo_vrootwidth())
                        self.assertLessEqual(dialog.winfo_y() + dialog.winfo_height(), window.winfo_vrooty() + window.winfo_vrootheight())
                        combo.set('second-backup')
                        confirm = next(w for row in dialog.winfo_children() for w in row.winfo_children()
                                       if isinstance(w, ttk.Button) and w.cget('text') == 'Confirm')
                        confirm.invoke()
                        checks.append('choice')
                    except BaseException as exc:
                        checks.append(repr(exc))
                        for w in window.winfo_children():
                            if isinstance(w, tk.Toplevel):
                                w.destroy()
                inspect_when_ready(inspect_choice)
                self.assertEqual(_gui_backup_choice(window, 'Restore', ('first-backup', 'second-backup'), 'en'), 'second-backup')
                self.assertEqual(checks, ['confirmation', 'choice'])
                self.assertFalse((root / '.env').exists())
                self.assertEqual((root / 'persona.txt').read_bytes(), b'Unchanged synthetic prompt\r\n')
            self.run_desktop(session, exercise)


if __name__ == '__main__':
    unittest.main()
