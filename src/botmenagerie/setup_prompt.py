"""Safe editing of the existing runtime prompt file, shared by Mena and Q栗."""
from __future__ import annotations

import os
import stat
import tempfile
import hashlib
from pathlib import Path, PureWindowsPath

from .setup_backups import (
    BackupError, create_backup, discard_created_backup, is_unsafe_link,
    read_verified_backup,
)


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
    if is_unsafe_link(root) or not root.is_dir():
        raise PromptEditError('Expected a regular profile directory')
    current = root
    for part in name.parts:
        current = current / part
        if is_unsafe_link(current):
            raise PromptEditError('Prompt paths must not use symbolic links')
    return current


def _bytes(path: Path, *, replacing: bool = False) -> bytes:
    try:
        if not path.is_file() or path.stat().st_size > MAX_PROMPT_BYTES:
            raise PromptEditError('Prompt file missing or oversized')
        with path.open('rb') as stream:
            payload = stream.read(MAX_PROMPT_BYTES + 1)
        text = payload.decode('utf-8')
        # Older editors could save a BOM with no body. Preserve those exact
        # bytes for recovery, never as input to the runtime or a new save.
        if (replacing and len(payload) <= MAX_PROMPT_BYTES and '\ufeff' in text
                and not text.replace('\ufeff', '').strip()):
            return payload
        validated_text(text)
        return payload
    except (OSError, UnicodeError):
        raise PromptEditError('Unable to read UTF-8 prompt file') from None


def validated_text(text: str) -> bytes:
    if not isinstance(text, str):
        raise PromptEditError('Prompt must be UTF-8 text')
    try:
        data = text.encode('utf-8')
    except UnicodeError:
        raise PromptEditError('Prompt must be UTF-8 text') from None
    # Ignore BOMs only when checking for content. Keep the original bytes.
    if len(data) > MAX_PROMPT_BYTES or b'\x00' in data or not text.replace('\ufeff', '').strip():
        raise PromptEditError('Prompt must be non-empty UTF-8 text up to 64 KiB')
    return data


def read_current(root: Path, selection: str) -> str:
    return _bytes(_location(root, selection)).decode('utf-8')


def read_replacement_source(root: Path, selection: str) -> str:
    """Snapshot the selected local file for comparison and backup only."""
    return _bytes(_location(root, selection), replacing=True).decode('utf-8')


def write_current(root: Path, selection: str, text: str, *,
                  expected: str | None = None, apply: bool = False,
                  reason: str = 'save') -> Path | None:
    """Preview or atomically replace a current prompt, saving a private rollback copy.

    No runtime restart is performed. Caller owns confirmation and optional
    optimistic concurrency via ``expected`` (from a prior read_current).
    """
    path = _location(root, selection)
    staged = validated_text(text)
    previous = _bytes(path, replacing=True)
    if expected is not None and previous.decode('utf-8') != expected:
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
        backup = create_backup(root, 'prompt', selection, previous, reason=reason)
        try:
            if _bytes(_location(root, selection), replacing=True) != previous:
                raise PromptEditError('Prompt changed before saving')
            # Keep the temporary file owner-only throughout the write/backup.
            # Restore its original mode only immediately before replacement.
            if os.name == 'posix':
                os.chmod(pending, stat.S_IMODE(path.stat().st_mode))
            os.replace(pending, path)
            return backup.relative_to(Path(root))
        except BaseException:
            discard_created_backup(backup, 'prompt')
            raise
    except BackupError as exc:
        raise PromptEditError(str(exc)) from None
    except OSError:
        raise PromptEditError('Unable to save prompt safely') from None
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def restore_current(root: Path, selection: str, backup_name: str, *,
                    expected: str | None = None, apply: bool = False,
                    expected_backup_sha256: str | None = None) -> Path | None:
    """Restore a backup created by this editor; back up current text again first."""
    _location(root, selection)
    try:
        payload = read_verified_backup(root, 'prompt', selection, backup_name)
        if expected_backup_sha256 is not None and hashlib.sha256(payload).hexdigest() != expected_backup_sha256:
            raise BackupError('Backup changed since preview')
        text = payload.decode('utf-8')
        validated_text(text)
    except BackupError as exc:
        raise PromptEditError(str(exc)) from None
    except UnicodeError:
        raise PromptEditError('Unable to read UTF-8 prompt file') from None
    return write_current(root, selection, text, expected=expected, apply=apply, reason='restore')
