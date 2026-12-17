"""Real Tkinter event-loop and SSH-like TUI smoke tests using synthetic profiles."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout

from botmenagerie.setup_wizard import Profile, Session, desktop, terminal


class SetupUIRealTests(unittest.TestCase):
    def test_tui_edits_current_prompt_without_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'persona.txt').write_text('original', encoding='utf-8')
            p = Profile('# ── 01 | Role ──\nBOT_NAME=Example\n'.encode('utf-8'), lambda v,r: None, frozenset())
            session = Session(root, p)
            with patch('sys.stdin.isatty', return_value=True), \
                 patch('builtins.input', side_effect=['p','e','edited in TUI','.save','y','q']), \
                 redirect_stdout(io.StringIO()):
                terminal(session)
            self.assertEqual((root / 'persona.txt').read_text(), 'edited in TUI')
            self.assertEqual(len(list((root / '.env.private/prompt-backups').glob('prompt-backup-*'))), 1)
            self.assertFalse((root / '.env').exists())

    def test_gui_shows_guild_id_and_safely_stages(self):
        try:
            import tkinter as tk
            from tkinter import ttk, messagebox
        except ImportError:
            self.skipTest('tkinter unavailable')
        old = tk.Tk
        try:
            probe = old()
            probe.withdraw()
            probe.destroy()
        except (tk.TclError, RuntimeError):
            self.skipTest('GUI display unavailable; use xvfb-run on Linux')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'persona.txt').write_text('original', encoding='utf-8')
            p = Profile('# ── 01 | Servers ──\nGUILDS_JSON=[]\nBOT_NAME=Example\n'.encode('utf-8'),
                        lambda v,r: None, frozenset(), guild_validator=lambda raw: [])
            session = Session(root, p)
            result = []
            class ControlledTk(old):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    self.after(350, self.exercise)
                    self.after(5000, self.destroy)
                def exercise(self):
                    try:
                        def descendants(w):
                            out = []
                            for child in w.winfo_children():
                                out.append(child)
                                out.extend(descendants(child))
                            return out
                        def button(w, label):
                            return next(x for x in descendants(w)
                                        if isinstance(x, ttk.Button) and x.cget('text') == label)
                        button(self, 'Edit servers').invoke()
                        dialog = next(x for x in descendants(self) if isinstance(x, tk.Toplevel))
                        tree = next(x for x in descendants(dialog) if isinstance(x, ttk.Treeview))
                        assert tuple(tree['columns']) == ('guild_id','mode','channels','members')
                        inputs = [x for x in descendants(dialog) if isinstance(x, ttk.Entry)]
                        for field, value in enumerate(['123','single','456','false','0','456']):
                            self.setvar(inputs[field].cget('textvariable'), value)
                        button(dialog, 'Stage add / update').invoke()
                        assert not (root / '.env').exists()
                        assert tree.item(tree.get_children()[0], 'values')[0] == '123'
                        button(dialog, 'Done (save later)').invoke()
                        button(self, 'Save').invoke()
                        assert Session(root, p).guild_entries()[0]['allow_members'] is False
                        result.append('PASS')
                    except BaseException as exc:
                        result.append(repr(exc))
                    self.destroy()
            with patch.object(tk, 'Tk', ControlledTk), patch.object(messagebox, 'askyesno', return_value=True):
                desktop(session)
            self.assertEqual(result, ['PASS'])

if __name__ == '__main__':
    unittest.main()
