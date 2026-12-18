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
            (root / 'system_prompt.txt').write_bytes('Q栗 original\n'.encode('utf-8'))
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

    def test_crlf_prompt_roundtrip_keeps_exact_backup_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'system_prompt.txt'
            original = 'Q栗 original\r\nsecond line\r\n'.encode('utf-8')
            edited = 'Q栗 edited\r\nsecond line\r\n'
            target.write_bytes(original)
            snapshot = read_current(root, 'system_prompt.txt')
            self.assertEqual(snapshot.encode('utf-8'), original)
            self.assertIsNone(write_current(root, 'system_prompt.txt', edited,
                                            expected=snapshot))
            self.assertEqual(target.read_bytes(), original)
            backup = write_current(root, 'system_prompt.txt', edited,
                                   expected=snapshot, apply=True)
            self.assertEqual((root / backup).read_bytes(), original)
            self.assertEqual(target.read_bytes(), edited.encode('utf-8'))
            restore_current(root, 'system_prompt.txt', backup.name,
                            expected=edited, apply=True)
            self.assertEqual(target.read_bytes(), original)
            # A newline-only external edit is still a stale byte revision.
            target.write_bytes(original.replace(b'\r\n', b'\n'))
            with self.assertRaises(PromptEditError):
                write_current(root, 'system_prompt.txt', edited,
                              expected=snapshot, apply=True)
            self.assertEqual(target.read_bytes(), original.replace(b'\r\n', b'\n'))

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


    def test_configuration_backup_and_restore(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.env').write_text('BOT_NAME=Original\n', encoding='utf-8')
            session = Session(root, profile())
            session.set('BOT_NAME', 'Updated')
            previous = session.save(apply=True)
            self.assertEqual((root / '.env').read_text(encoding='utf-8').strip(),
                             "BOT_NAME='Updated'")
            self.assertIn(previous.name, session.configuration_backups())
            session.restore_configuration(previous.name, apply=False)
            self.assertIn('Updated', (root / '.env').read_text(encoding='utf-8'))
            saved = session.restore_configuration(previous.name, apply=True)
            self.assertTrue(saved.exists())
            self.assertIn('Original', (root / '.env').read_text(encoding='utf-8'))

    def test_cli_batch_configuration_preview_and_apply(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            command = ['config-import', '--root', str(root)]
            data = '{"BOT_NAME":"NewBot"}'
            with patch('sys.stdin', io.StringIO(data)):
                self.assertEqual(main(command, profile=profile()), 0)
            self.assertFalse((root / '.env').exists())
            with patch('sys.stdin', io.StringIO(data)):
                self.assertEqual(main(command + ['--apply'], profile=profile()), 0)
            self.assertEqual(Session(root, profile()).value('BOT_NAME'), 'NewBot')
            with patch('sys.stdin', io.StringIO('ViaCLI\n')):
                self.assertEqual(main(['set', '--root', str(root), '--key', 'BOT_NAME',
                                       '--stdin-value', '--apply'], profile=profile()), 0)
            self.assertEqual(Session(root, profile()).value('BOT_NAME'), 'ViaCLI')

    def test_config_export_masks_secret_values(self):
        from contextlib import redirect_stdout
        raw = ('# ── 01 | Identity ──\nBOT_NAME=Menagerie\n'
               'DISCORD_TOKEN=replace_me\n').encode('utf-8')
        custom = Profile(raw, lambda values, root: None, frozenset({'DISCORD_TOKEN'}))
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.env').write_text('BOT_NAME=Test\nDISCORD_TOKEN=do_not_print_me\n',
                                       encoding='utf-8')
            capture = io.StringIO()
            with redirect_stdout(capture):
                self.assertEqual(main(['config-export', '--root', str(root)],
                                      profile=custom), 0)
            self.assertNotIn('do_not_print_me', capture.getvalue())
            self.assertIn('[set]', capture.getvalue())

    def test_unsaved_prompt_selection_cannot_claim_runtime_activation(self):
        from botmenagerie.setup_model import SetupError
        raw = ('# ── 01 | Role ──\nPROMPT_FILE=persona.txt\n').encode('utf-8')
        custom = Profile(raw, lambda values, root: None, frozenset(),
                         prompt_default='persona.txt')
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'persona.txt').write_text('current', encoding='utf-8')
            (root / 'alternate.txt').write_text('alternate', encoding='utf-8')
            session = Session(root, custom)
            session.read_prompt()
            session.set('PROMPT_FILE', 'alternate.txt')
            with self.assertRaises(SetupError):
                session.save_prompt('not activated', apply=True)
            self.assertEqual((root / 'alternate.txt').read_text(), 'alternate')

    def test_cli_config_restore_preview_and_apply(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.env').write_text('BOT_NAME=Old\n', encoding='utf-8')
            s = Session(root, profile())
            s.set('BOT_NAME', 'New')
            backup = s.save(apply=True)
            command = ['config-restore', '--root', str(root), '--backup', backup.name]
            self.assertEqual(main(command, profile=profile()), 0)
            self.assertEqual(Session(root, profile()).value('BOT_NAME'), 'New')
            self.assertEqual(main(command + ['--apply'], profile=profile()), 0)
            self.assertEqual(Session(root, profile()).value('BOT_NAME'), 'Old')


if __name__ == '__main__':
    unittest.main()
