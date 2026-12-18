"""Target-bound backups; synthetic data only, no preview contents in logs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
import hashlib
import json
import os
import shutil
import stat
import subprocess
from types import SimpleNamespace

from botmenagerie.setup_prompt import PromptEditError, restore_current, write_current
from botmenagerie.setup_prompt import read_current
from botmenagerie.setup_model import SetupError, save_env
from botmenagerie.setup_backups import (
    BackupError, create_backup, inspect_backup, list_backups,
    read_backup_preview, read_verified_backup,
)


class BackupScopeTests(unittest.TestCase):
    def test_cross_target_restore_is_rejected_even_with_same_original_bytes(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = b'synthetic-shared-original\r\n'
            (root/'A.txt').write_bytes(original)
            (root/'B.txt').write_bytes(original)
            backup = write_current(root, 'A.txt', 'synthetic-edited\r\n', apply=True)
            with self.assertRaises(PromptEditError):
                restore_current(root, 'B.txt', backup.name, expected=original.decode(), apply=True)
            self.assertEqual((root/'B.txt').read_bytes(), original)

    def test_anonymous_prompt_backup_is_not_guessed(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'B.txt').write_bytes(b'synthetic-current')
            directory = root/'.env.private/prompt-backups'
            directory.mkdir(parents=True)
            anonymous = directory/'prompt-backup-legacy.txt'
            anonymous.write_bytes(b'synthetic-legacy')
            with self.assertRaises(PromptEditError):
                restore_current(root, 'B.txt', anonymous.name, apply=True)
            self.assertEqual((root/'B.txt').read_bytes(), b'synthetic-current')
            self.assertTrue(anonymous.exists())

    def test_restore_can_be_undone_and_records_both_reasons(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            old = b'synthetic-original\r\nsecond\r\n'
            new = 'synthetic-new\r\nsecond\r\n'
            target = root/'A.txt'
            target.write_bytes(old)
            saved = write_current(root, 'A.txt', new, expected=old.decode(), apply=True)
            original_record = inspect_backup(root, 'prompt', saved.name)
            self.assertTrue(original_record.verified)
            self.assertEqual(original_record.target, 'A.txt')
            self.assertEqual(original_record.reason, 'save')
            self.assertEqual(original_record.time_source, 'application_utc')
            self.assertEqual(original_record.created_at_utc, original_record.created_at)
            self.assertEqual(datetime.fromisoformat(original_record.created_at.replace('Z', '+00:00')).utcoffset(), timezone.utc.utcoffset(None))
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            restore_current(root, 'A.txt', saved.name, expected=new, apply=False)
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})
            undo = restore_current(root, 'A.txt', saved.name, expected=new, apply=True)
            self.assertEqual(target.read_bytes(), old)
            self.assertEqual(inspect_backup(root, 'prompt', undo.name).reason, 'restore')
            restore_current(root, 'A.txt', undo.name, expected=old.decode(), apply=True)
            self.assertEqual(target.read_bytes(), new.encode())
            if os.name == 'posix':
                directory = root/'.env.private/prompt-backups'
                self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
                for item in directory.iterdir():
                    self.assertEqual(stat.S_IMODE(item.stat().st_mode), 0o600)

    def test_reviewed_backup_version_is_checked_again(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'A.txt').write_bytes(b'synthetic-old')
            saved = write_current(root, 'A.txt', 'synthetic-current', apply=True)
            with self.assertRaises(PromptEditError):
                restore_current(root, 'A.txt', saved.name, expected='synthetic-current',
                                expected_backup_sha256='0'*64, apply=True)
            self.assertEqual((root/'A.txt').read_bytes(), b'synthetic-current')

    def test_legacy_list_and_preview_preserve_unknown_files_without_guessing(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root/'.env.private/prompt-backups'
            directory.mkdir(parents=True)
            legacy = directory/'prompt-backup-legacy.txt'
            legacy.write_bytes(b'synthetic-legacy')
            retained = directory/'owner-retained.bin'
            retained.write_bytes(b'owner-kept')
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            record, = list_backups(root, 'prompt')
            self.assertFalse(record.verified)
            self.assertIsNone(record.target)
            self.assertIsNone(record.created_at)
            self.assertIsNone(record.reason)
            self.assertIsNone(record.time_source)
            self.assertEqual(read_backup_preview(root, 'prompt', legacy.name), b'synthetic-legacy')
            with self.assertRaises(BackupError):
                read_verified_backup(root, 'prompt', 'A.txt', legacy.name)
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_sorting_uses_recorded_utc_time_not_filename_or_filesystem_mtime(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            records = []
            for index in range(7):
                instant = datetime(2026, 12, 17, 1, 2, 3, index, tzinfo=timezone.utc)
                with patch('botmenagerie.setup_backups.datetime') as clock:
                    clock.now.return_value = instant
                    clock.fromisoformat.side_effect = datetime.fromisoformat
                    backup = create_backup(root, 'prompt', 'A.txt', f'synthetic-{index}'.encode())
                os.utime(backup, (100-index, 100-index))
                records.append(backup)
            listed = list_backups(root, 'prompt')
            self.assertEqual([r.name for r in listed], [p.name for p in reversed(records)])
            self.assertTrue(all(r.verified for r in listed))
            self.assertEqual(len(list(root.rglob('prompt-backup-*.txt'))), 7)

    def test_metadata_content_and_schema_tampering_are_refused(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            backup = create_backup(root, 'prompt', 'A.txt', b'synthetic-old')
            metadata = backup.parent/('.prompt-metadata-'+backup.name+'.json')
            original = metadata.read_bytes()
            for key, value in [('target', '../outside'), ('target', 'B.txt'),
                               ('schema', 2), ('kind', 'env'), ('reason', 'unknown'),
                               ('time_source', 'filesystem_mtime'), ('created_at', 'invalid'),
                               ('size', 1), ('sha256', '0'*64)]:
                with self.subTest(field=key):
                    data = json.loads(original)
                    data[key] = value
                    metadata.write_text(json.dumps(data), encoding='utf-8')
                    with self.assertRaises(BackupError):
                        read_verified_backup(root, 'prompt', 'A.txt', backup.name)
            metadata.write_bytes(original)
            backup.write_bytes(b'synthetic-altered')
            with self.assertRaises(BackupError):
                read_verified_backup(root, 'prompt', 'A.txt', backup.name)

    def test_symlink_and_oversized_or_unsafe_backup_paths_are_refused(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            backup = create_backup(root, 'prompt', 'A.txt', b'synthetic-old')
            for name in ('../outside', '/outside', 'prompt-backup-bad\x1b.txt',
                         'prompt-backup-bad.json', 'C:\\wrong\\file'):
                with self.subTest(name=name), self.assertRaises(BackupError):
                    read_backup_preview(root, 'prompt', name)
            backup.write_bytes(b'x'*65537)
            with self.assertRaises(BackupError):
                read_backup_preview(root, 'prompt', backup.name)
            backup.write_bytes(b'synthetic-old')
            metadata = backup.parent/('.prompt-metadata-'+backup.name+'.json')
            metadata.unlink()
            real = root/'retained-metadata'
            real.write_bytes(b'{}')
            try:
                metadata.symlink_to(real)
            except OSError:
                return
            with self.assertRaises(BackupError):
                read_verified_backup(root, 'prompt', 'A.txt', backup.name)

    def test_metadata_failure_keeps_original_and_existing_backups(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root/'A.txt'
            target.write_bytes(b'synthetic-original')
            first = write_current(root, 'A.txt', 'synthetic-current', apply=True)
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            with patch('botmenagerie.setup_backups._write_private', side_effect=OSError('synthetic failure')):
                with self.assertRaises(PromptEditError):
                    write_current(root, 'A.txt', 'synthetic-new', apply=True)
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})
            self.assertTrue((root/first).exists())

    def test_target_replace_failure_rolls_back_only_the_new_pair(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'A.txt').write_bytes(b'synthetic-original')
            write_current(root, 'A.txt', 'synthetic-current', apply=True)
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            with patch('botmenagerie.setup_prompt.os.replace', side_effect=OSError('synthetic failure')):
                with self.assertRaises(PromptEditError):
                    write_current(root, 'A.txt', 'synthetic-new', apply=True)
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_existing_unknown_metadata_is_not_deleted_on_collision(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            unknown = root/'owner-retained-metadata'
            unknown.write_bytes(b'owner-kept')
            with patch('botmenagerie.setup_backups._metadata_path', return_value=unknown):
                with self.assertRaises(BackupError):
                    create_backup(root, 'prompt', 'A.txt', b'synthetic-original')
            self.assertEqual(unknown.read_bytes(), b'owner-kept')
            self.assertEqual(list((root/'.env.private/prompt-backups').glob('prompt-backup-*.txt')), [])

    def test_env_metadata_and_failure_rollback_do_not_expose_or_delete_values(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root/'.env'
            original = b'BOT_NAME=old\r\nUNKNOWN_SECRET=synthetic-private\r\n'
            current = b'BOT_NAME=new\r\nUNKNOWN_SECRET=synthetic-other\r\n'
            path.write_bytes(original)
            backup = save_env(path, current, original=original, apply=True)
            record = inspect_backup(root, 'env', backup.name)
            self.assertTrue(record.verified)
            self.assertEqual(record.target, '.env')
            self.assertEqual(record.reason, 'save')
            self.assertNotIn('synthetic-private', repr(record))
            self.assertEqual(read_verified_backup(root, 'env', '.env', backup.name), original)
            self.assertEqual(len(list_backups(root, 'env')), 1)
            before = {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            with patch('botmenagerie.setup_model.os.replace', side_effect=OSError('synthetic failure')):
                with self.assertRaises(SetupError):
                    save_env(path, original, original=current, apply=True, reason='restore')
            self.assertEqual(before, {p.relative_to(root): p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_missing_list_is_empty_but_unsafe_existing_location_is_not_empty(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertEqual(list_backups(root, 'prompt'), ())
            (root/'.env.private').write_bytes(b'owner-retained-file')
            with self.assertRaises(BackupError):
                list_backups(root, 'prompt')
            self.assertEqual((root/'.env.private').read_bytes(), b'owner-retained-file')

    def test_duplicate_or_oversized_metadata_is_rejected(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            backup = create_backup(root, 'prompt', 'A.txt', b'synthetic-original')
            metadata = backup.parent/('.prompt-metadata-'+backup.name+'.json')
            original = metadata.read_bytes()
            duplicate = original.rstrip().removesuffix(b'}') + b',"target":"B.txt"}'
            for payload in (duplicate, b' '*8193):
                with self.subTest(kind='duplicate' if payload == duplicate else 'oversized'):
                    metadata.write_bytes(payload)
                    with self.assertRaises(BackupError):
                        read_verified_backup(root, 'prompt', 'A.txt', backup.name)

    def test_concurrent_change_during_backup_is_preserved(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root/'A.txt'
            target.write_bytes(b'synthetic-original')
            real_create = create_backup
            def concurrent(*args, **kwargs):
                result = real_create(*args, **kwargs)
                target.write_bytes(b'synthetic-external-change')
                return result
            with patch('botmenagerie.setup_prompt.create_backup', side_effect=concurrent):
                with self.assertRaises(PromptEditError):
                    write_current(root, 'A.txt', 'synthetic-edited', apply=True)
            self.assertEqual(target.read_bytes(), b'synthetic-external-change')
            self.assertEqual(list((root/'.env.private/prompt-backups').iterdir()), [])

    def test_env_anonymous_metadata_unknown_and_preview_are_not_upgraded(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            backup = root/'.env.setup-backup-legacy'
            payload = b'UNKNOWN_SECRET=synthetic-private\r\n'
            backup.write_bytes(payload)
            self.assertEqual(read_backup_preview(root, 'env', backup.name), payload)
            with self.assertRaises(BackupError):
                read_verified_backup(root, 'env', '.env', backup.name)
            self.assertFalse(list_backups(root, 'env')[0].verified)
            self.assertEqual(set(root.iterdir()), {backup})

    def test_junction_reparse_points_are_refused_like_symbolic_links(self):
        if not hasattr(Path, 'is_junction'):
            self.skipTest('Junction detection is not provided by this Python')
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root/'linked'
            folder.mkdir()
            (folder/'A.txt').write_bytes(b'synthetic-original')
            with patch.object(Path, 'is_junction', lambda path: path == folder, create=True):
                with self.assertRaises(PromptEditError):
                    read_current(root, 'linked/A.txt')
                with self.assertRaises(PromptEditError):
                    write_current(root, 'linked/A.txt', 'synthetic-edited', apply=True)
            with patch.object(Path, 'is_junction', lambda path: path == root, create=True):
                with self.assertRaises(PromptEditError):
                    read_current(root, 'linked/A.txt')
                with self.assertRaises(SetupError):
                    save_env(root/'.env', b'BOT_NAME=synthetic\n', original=None, apply=True)
            self.assertEqual((folder/'A.txt').read_bytes(), b'synthetic-original')
            self.assertFalse((root/'.env').exists())

    def test_reparse_attribute_fallback_without_python_312_junction_api(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root/'linked'
            folder.mkdir()
            (folder/'A.txt').write_bytes(b'synthetic-original')
            real_lstat = Path.lstat
            def attributes(path):
                if path == folder:
                    return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
                return real_lstat(path)
            # Python 3.11 exposes the Windows attributes but no is_junction API.
            with patch.object(Path, 'is_junction', None, create=True), patch.object(Path, 'lstat', attributes):
                with self.assertRaises(PromptEditError):
                    read_current(root, 'linked/A.txt')
                with self.assertRaises(PromptEditError):
                    write_current(root, 'linked/A.txt', 'synthetic-edited', apply=True)
            self.assertEqual((folder/'A.txt').read_bytes(), b'synthetic-original')

    @unittest.skipUnless(os.name == 'nt', 'Native NTFS junction requires Windows')
    def test_native_windows_junctions_cannot_escape_profile_or_backup_directory(self):
        shell = shutil.which('pwsh') or shutil.which('powershell')
        self.assertIsNotNone(shell, 'Windows PowerShell is required for native junction acceptance')
        with TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base/'profile'
            outside = base/'isolated-outside'
            root.mkdir()
            outside.mkdir()
            target = outside/'A.txt'
            target.write_bytes(b'synthetic-original')
            links = []
            def junction(path, destination):
                # Both link and target are controlled children of this test only.
                self.assertTrue(path.absolute().is_relative_to(base.absolute()))
                self.assertTrue(destination.absolute().is_relative_to(base.absolute()))
                quote = lambda value: "'"+str(value).replace("'", "''")+"'"
                command = ('New-Item -ItemType Junction -Path '+quote(path)
                           +' -Target '+quote(destination)+' -ErrorAction Stop | Out-Null')
                result = subprocess.run(
                    [shell, '-NoProfile', '-NonInteractive', '-Command', command],
                    capture_output=True, timeout=20,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self.assertEqual(result.returncode, 0, 'Unable to create isolated NTFS junction')
                links.append(path)
                attributes = path.lstat().st_file_attributes
                self.assertTrue(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            try:
                junction(root/'linked', outside)
                with self.assertRaises(PromptEditError):
                    read_current(root, 'linked/A.txt')
                with self.assertRaises(PromptEditError):
                    write_current(root, 'linked/A.txt', 'synthetic-edited', apply=True)
                junction(base/'profile-alias', root)
                with self.assertRaises(SetupError):
                    save_env(base/'profile-alias/.env', b'BOT_NAME=synthetic\n', original=None, apply=True)
                junction(root/'.env.private', outside)
                with self.assertRaises(BackupError):
                    list_backups(root, 'prompt')
                self.assertEqual(target.read_bytes(), b'synthetic-original')
                self.assertEqual(set(outside.iterdir()), {target})
                self.assertFalse((root/'.env').exists())
                self.assertFalse(list(root.glob('.prompt-pending-*')))
            finally:
                for link in reversed(links):
                    self.assertTrue(link.absolute().is_relative_to(base.absolute()))
                    self.assertTrue(link.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                    # rmdir removes the junction itself; its isolated target stays.
                    link.rmdir()
