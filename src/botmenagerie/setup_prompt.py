"""Safe editing of the existing runtime prompt file, shared by Mena and Q栗."""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path, PureWindowsPath


class PromptEditError(ValueError):
    """User-facing error without exposing file contents or private paths."""


MAX_PROMPT_BYTES = 65536


def _location(root: Path, selection: str) -> Path:
    """Accept only an existing local relative path without symlink traversal."""
    if not isinstance(selection, str) or not selection or '\\' in selection:
        raise PromptEditError('Expected a relative local prompt path')
    name = Path(selection)
    windows = PureWindowsPath(selection)
    if (name.is_absolute() or windows.is_absolute() or windows.drive
            or any(part in ('.', '..') for part in selection.split('/'))
            or not name.parts or len(name.parts) > 8):
        raise PromptEditError('Prompt path must stay in the profile directory')
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise PromptEditError('Expected a regular profile directory')
    current = root
    for part in name.parts:
        current = current / part
        if current.is_symlink():
            raise PromptEditError('Prompt paths must not use symbolic links')
    return current


def _bytes(path: Path) -> bytes:
    try:
        if not path.is_file() or path.stat().st_size > MAX_PROMPT_BYTES:
            raise PromptEditError('Prompt file missing or oversized')
        payload = path.read_bytes()
        if not payload or b'\x00' in payload or not payload.decode('utf-8').strip():
            raise PromptEditError('Prompt must contain non-empty UTF-8 text')
        return payload
    except (OSError, UnicodeError):
        raise PromptEditError('Unable to read UTF-8 prompt file') from None


def _validate_text(text: str) -> bytes:
    if not isinstance(text, str):
        raise PromptEditError('Prompt must be UTF-8 text')
    try:
        data = text.encode('utf-8')
    except UnicodeError:
        raise PromptEditError('Prompt must be UTF-8 text') from None
    if not data or len(data) > MAX_PROMPT_BYTES or b'\x00' in data or not text.strip():
        raise PromptEditError('Prompt must be non-empty UTF-8 text up to 64 KiB')
    return data


def read_current(root: Path, selection: str) -> str:
    return _bytes(_location(root, selection)).decode('utf-8')


def _backup_directory(root: Path) -> Path:
    root = Path(root)
    private = root / '.env.private'
    backups = private / 'prompt-backups'
    try:
        for folder in (private, backups):
            folder.mkdir(mode=0o700, exist_ok=True)
            if folder.is_symlink() or not folder.is_dir():
                raise PromptEditError('Expected private backup directory')
            if os.name == 'posix' and stat.S_IMODE(folder.stat().st_mode) & 0o077:
                raise PromptEditError('Private backup directory permissions too broad')
        return backups
    except OSError:
        raise PromptEditError('Unable to prepare private prompt backup') from None


def write_current(root: Path, selection: str, text: str, *,
                  expected: str | None = None, apply: bool = False) -> Path | None:
    """Preview or atomically replace a current prompt, saving a private rollback copy.

    No runtime restart is performed. Caller owns confirmation and optional
    optimistic concurrency via ``expected`` (from a prior read_current).
    """
    path = _location(root, selection)
    staged = _validate_text(text)
    previous = _bytes(path)
    if expected is not None and previous != _validate_text(expected):
        raise PromptEditError('Prompt changed since it was opened')
    if not apply or previous == staged:
        return None
    pending = None
    try:
        fd, filename = tempfile.mkstemp(prefix='.prompt-pending-', dir=path.parent)
        pending = Path(filename)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(staged)
            stream.flush()
            os.fsync(stream.fileno())
        folder = _backup_directory(root)
        backup_fd, backup_name = tempfile.mkstemp(prefix='prompt-backup-', suffix='.txt', dir=folder)
        backup = Path(backup_name)
        try:
            with os.fdopen(backup_fd, 'wb') as stream:
                if hasattr(os, 'fchmod'):
                    os.fchmod(stream.fileno(), 0o600)
                stream.write(previous)
                stream.flush()
                os.fsync(stream.fileno())
            if _bytes(path) != previous:
                raise PromptEditError('Prompt changed before saving')
            # Keep the temporary file owner-only throughout the write/backup.
            # Restore its original mode only immediately before replacement.
            if os.name == 'posix':
                os.chmod(pending, stat.S_IMODE(path.stat().st_mode))
            os.replace(pending, path)
            return backup.relative_to(Path(root))
        except BaseException:
            backup.unlink(missing_ok=True)
            raise
    except OSError:
        raise PromptEditError('Unable to save prompt safely') from None
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def restore_current(root: Path, selection: str, backup_name: str, *,
                    expected: str | None = None, apply: bool = False) -> Path | None:
    """Restore a backup created by this editor; back up current text again first."""
    if (not isinstance(backup_name, str) or '/' in backup_name or '\\' in backup_name
            or not backup_name.startswith('prompt-backup-')
            or not backup_name.endswith('.txt')):
        raise PromptEditError('Expected a prompt backup filename')
    private = Path(root) / '.env.private'
    directory = private / 'prompt-backups'
    if private.is_symlink() or directory.is_symlink() or not directory.is_dir():
        raise PromptEditError('Prompt backup directory missing')
    backup = directory / backup_name
    if backup.is_symlink():
        raise PromptEditError('Prompt backup must not be a symbolic link')
    return write_current(root, selection, _bytes(backup).decode('utf-8'),
                         expected=expected, apply=apply)
