"""Runtime-prompt editing acceptance: shared API, safe rollback and offline CLI."""
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from botmenagerie.setup_prompt import PromptEditError, read_current, write_current, restore_current
from botmenagerie.setup_wizard import Profile, Session, main


def profile(default='system_prompt.txt'):
    # Synthetic profile: isolate file editor from Discord credentials/providers.
    raw = ('# ── 01 | Role settings ──\nBOT_NAME=Example\n').encode('utf-8')
    return Profile(raw, lambda values, root: None, frozenset(), prompt_default=default)


class PromptFileTests(unittest.TestCase):
    def test_preview_save_backup_and_restore(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'system_prompt.txt').write_text('Q栗 original\n', encoding='utf-8')
            self.assertIsNone(write_current(root, 'system_prompt.txt', 'Q栗 edited\n',
                                            expected='Q栗 original\n'))
            self.assertEqual(read_current(root, 'system_prompt.txt'), 'Q栗 original\n')
            backup = write_current(root, 'system_prompt.txt', 'Q栗 edited\n',
                                   expected='Q栗 original\n', apply=True)
            self.assertTrue((root / backup).is_file())
            self.assertEqual(read_current(root, 'system_prompt.txt'), 'Q栗 edited\n')
            next_backup = restore_current(root, 'system_prompt.txt', backup.name,
                                          expected='Q栗 edited\n', apply=True)
            self.assertTrue((root / next_backup).exists())
            self.assertEqual(read_current(root, 'system_prompt.txt'), 'Q栗 original\n')

    def test_refuse_stale_revision(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'persona.txt').write_text('original', encoding='utf-8')
            (root / 'persona.txt').write_text('updated externally', encoding='utf-8')
            with self.assertRaises(PromptEditError):
                write_current(root, 'persona.txt', 'new text',
                              expected='original', apply=True)
            self.assertEqual((root / 'persona.txt').read_text(), 'updated externally')

    def test_reject_absolute_traversal_and_symlink(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'persona.txt').write_text('original', encoding='utf-8')
            for bad in ('../outside', '/etc/passwd', 'C:\\wrong\\file',
                        'a/../secret', './persona.txt'):
                with self.subTest(path=bad), self.assertRaises(PromptEditError):
                    read_current(root, bad)
            try:
                (root / 'linked.txt').symlink_to(root / 'persona.txt')
            except (OSError, NotImplementedError):
                return
            with self.assertRaises(PromptEditError):
                read_current(root, 'linked.txt')

    def test_refuse_invalid_utf8_or_nul(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'persona.txt').write_bytes(b'\xff')
            with self.assertRaises(PromptEditError):
                read_current(root, 'persona.txt')
            (root / 'persona.txt').write_text('valid', encoding='utf-8')
            with self.assertRaises(PromptEditError):
                write_current(root, 'persona.txt', 'bad\x00', apply=True)
            self.assertEqual((root / 'persona.txt').read_text(), 'valid')

    def test_session_edits_existing_runtime_file_without_env_change(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'system_prompt.txt'
            target.write_text('existing role', encoding='utf-8')
            session = Session(root, profile())
            self.assertEqual(session.read_prompt(), 'existing role')
            self.assertIsNone(session.save_prompt('edited role', apply=False))
            self.assertEqual(target.read_text(), 'existing role')
            backup = session.save_prompt('edited role', apply=True)
            self.assertTrue((root / backup).is_file())
            self.assertEqual(target.read_text(), 'edited role')
            self.assertFalse((root / '.env').exists())
            session.restore_prompt(backup.name, apply=True)
            self.assertEqual(target.read_text(), 'existing role')

    def test_profile_without_prompt_key_keeps_runtime_default(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'system_prompt.txt').write_text('true runtime prompt', encoding='utf-8')
            (root / 'persona.txt').write_text('wrong old option', encoding='utf-8')
            (root / '.env').write_text('PROMPT_FILE=persona.txt\n', encoding='utf-8')
            session = Session(root, profile())
            self.assertEqual(session.selected_prompt(), 'system_prompt.txt')
            self.assertEqual(session.read_prompt(), 'true runtime prompt')

    def test_cli_prompt_edit_is_preview_then_apply(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'system_prompt.txt'
            target.write_text('original', encoding='utf-8')
            with patch('sys.stdin', io.StringIO('new role')):
                self.assertEqual(main(['prompt-edit', '--root', str(root)], profile=profile()), 0)
            self.assertEqual(target.read_text(), 'original')
            with patch('sys.stdin', io.StringIO('new role')):
                self.assertEqual(main(['prompt-edit', '--root', str(root), '--apply'],
                                      profile=profile()), 0)
            self.assertEqual(target.read_text(), 'new role')
            self.assertFalse((root / '.env').exists())


if __name__ == '__main__':
    unittest.main()
