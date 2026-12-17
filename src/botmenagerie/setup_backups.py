"""Target-bound local backup metadata; no deletion or inferred legacy provenance.

Times come from the application's UTC clock, not filesystem modification times.
Metadata and payload hashes prevent accidental cross-target or damaged restores;
they are not signatures against a malicious local file owner.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import tempfile


class BackupError(ValueError):
    """Sanitized backup failure; no settings, contents or absolute paths."""


UNVERIFIED = 'Backup source or time is unverified; direct restore refused'
INVALID = 'Backup metadata or content is invalid'
MISMATCH = 'Backup belongs to a different target'
LIMITS = {'prompt': 65536, 'env': 1000000}
SCHEMA = 1


@dataclass(frozen=True)
class BackupRecord:
    name: str
    kind: str
    target: str | None = None
    created_at: str | None = None
    reason: str | None = None
    sha256: str | None = None
    size: int | None = None
    verified: bool = False
    problem: str | None = UNVERIFIED

    @property
    def created_at_utc(self):
        return self.created_at

    @property
    def time_source(self):
        return 'application_utc' if self.verified else None


def _target(kind: str, target: str) -> str:
    if kind not in LIMITS or not isinstance(target, str):
        raise BackupError('Unsafe backup path')
    if kind == 'env':
        if target != '.env':
            raise BackupError('Unsafe backup path')
        return target
    path = Path(target)
    windows = PureWindowsPath(target)
    if (not target or not target.isprintable() or '\\' in target or ':' in target
            or path.is_absolute() or windows.is_absolute()
            or windows.drive or len(path.parts) > 8
            or any(part in ('', '.', '..') for part in target.split('/'))):
        raise BackupError('Unsafe backup path')
    # Keep exact relative spelling: uncertain Windows aliases are rejected, not
    # guessed to be the same target. This is deliberately fail-closed.
    return path.as_posix()


def is_unsafe_link(path: Path) -> bool:
    """Reject links/reparse points, including junctions on Python 3.11."""
    if path.is_symlink():
        return True
    junction = getattr(path, 'is_junction', None)
    if junction is not None and junction():
        return True
    try:
        attributes = getattr(path.lstat(), 'st_file_attributes', 0)
        return bool(attributes & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
    except OSError:
        return False


def _regular_directory(path: Path):
    if is_unsafe_link(path) or not path.is_dir():
        raise BackupError('Unsafe backup path')


def _directory(root: Path, kind: str, *, create=False) -> Path:
    if kind not in LIMITS:
        raise BackupError('Unsafe backup path')
    root = Path(root)
    _regular_directory(root)
    if kind == 'env':
        return root
    directory = root
    for part in ('.env.private', 'prompt-backups'):
        directory = directory/part
        if create:
            directory.mkdir(mode=0o700, exist_ok=True)
        _regular_directory(directory)
        if create and os.name == 'posix' and stat.S_IMODE(directory.stat().st_mode) & 0o077:
            raise BackupError('Private backup directory permissions too broad')
    return directory


def _name(kind: str, name: str) -> str:
    prefix = 'prompt-backup-' if kind == 'prompt' else '.env.setup-backup-'
    if (kind not in LIMITS or not isinstance(name, str) or len(name) > 160
            or not name.startswith(prefix) or '/' in name or '\\' in name
            or not re.fullmatch(r'[A-Za-z0-9._-]+', name)
            or (kind == 'prompt' and not name.endswith('.txt'))
            or name.endswith(('.json', '.metadata'))):
        raise BackupError('Unsafe backup path')
    return name


def _metadata_path(directory: Path, kind: str, name: str) -> Path:
    if kind == 'env':
        return directory/('.env.setup-metadata-'+name.removeprefix('.env.setup-backup-')+'.json')
    return directory/('.prompt-metadata-'+name+'.json')


def _read(path: Path, limit: int) -> bytes:
    try:
        mode = path.lstat().st_mode
        if is_unsafe_link(path) or not stat.S_ISREG(mode) or path.stat().st_size > limit:
            raise BackupError(INVALID)
        with path.open('rb') as stream:
            payload = stream.read(limit+1)
        if len(payload) > limit:
            raise BackupError(INVALID)
        return payload
    except OSError:
        raise BackupError(INVALID) from None


def read_backup_preview(root: Path, kind: str, name: str) -> bytes:
    """Bounded local-only preview; never establishes source or restore safety."""
    try:
        directory = _directory(root, kind)
        return _read(directory/_name(kind, name), LIMITS[kind])
    except OSError:
        raise BackupError(INVALID) from None


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate')
        result[key] = value
    return result


def inspect_backup(root: Path, kind: str, name: str) -> BackupRecord:
    """Inspect one regular payload and its exact sidecar, without modifying it."""
    _name(kind, name)
    try:
        directory = _directory(root, kind)
        payload = _read(directory/name, LIMITS[kind])
        sidecar = _metadata_path(directory, kind, name)
        if not sidecar.exists() and not sidecar.is_symlink():
            return BackupRecord(name, kind, size=len(payload))
        raw = _read(sidecar, 8192)
        meta = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_pairs)
        expected_keys = {'schema', 'kind', 'target', 'created_at', 'time_source',
                         'reason', 'sha256', 'size', 'name'}
        if (not isinstance(meta, dict) or set(meta) != expected_keys
                or type(meta['schema']) is not int or meta['schema'] != SCHEMA
                or meta['kind'] != kind or meta['name'] != name
                or meta['time_source'] != 'application_utc'
                or meta['reason'] not in ('save', 'restore')
                or type(meta['size']) is not int or meta['size'] != len(payload)
                or not isinstance(meta['sha256'], str)
                or meta['sha256'] != hashlib.sha256(payload).hexdigest()
                or not isinstance(meta['created_at'], str)
                or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z', meta['created_at'])):
            raise BackupError(INVALID)
        created = datetime.fromisoformat(meta['created_at'].replace('Z', '+00:00'))
        if created.utcoffset() != timezone.utc.utcoffset(created):
            raise BackupError(INVALID)
        target = _target(kind, meta['target'])
        return BackupRecord(name, kind, target, meta['created_at'], meta['reason'],
                            meta['sha256'], meta['size'], True, None)
    except (BackupError, OSError, ValueError, TypeError, UnicodeError, OverflowError):
        return BackupRecord(name, kind, problem=INVALID)


def list_backups(root: Path, kind: str, target=None) -> tuple[BackupRecord, ...]:
    """All payload records, verified UTC newest first; legacy remains unknown.

    ``target`` is accepted for callers' convenience but deliberately does not
    filter: local users can inspect old/foreign records, never restore them by
    guessing provenance. No metadata or file timestamps are created here.
    """
    root = Path(root)
    _regular_directory(root)
    if kind == 'prompt':
        parent = root
        for part in ('.env.private', 'prompt-backups'):
            parent = parent/part
            if not parent.exists() and not is_unsafe_link(parent):
                return ()
            _regular_directory(parent)
    try:
        directory = _directory(root, kind)
        pattern = 'prompt-backup-*.txt' if kind == 'prompt' else '.env.setup-backup-*'
        records = []
        for path in directory.glob(pattern):
            try:
                _name(kind, path.name)
            except BackupError:
                continue
            # Unknown links are never followed or silently upgraded to metadata.
            if is_unsafe_link(path) or not path.is_file():
                records.append(BackupRecord(path.name, kind, problem=INVALID))
            else:
                records.append(inspect_backup(root, kind, path.name))
        records.sort(key=lambda item: (item.verified, item.created_at or '', item.name), reverse=True)
        return tuple(records)
    except OSError:
        raise BackupError(INVALID) from None


def read_verified_backup(root: Path, kind: str, target: str, name: str) -> bytes:
    target = _target(kind, target)
    record = inspect_backup(root, kind, name)
    if not record.verified:
        raise BackupError(record.problem or UNVERIFIED)
    if record.target != target:
        raise BackupError(MISMATCH)
    payload = read_backup_preview(root, kind, name)
    # Re-read integrity after inspection, before returning any restore bytes.
    if hashlib.sha256(payload).hexdigest() != record.sha256 or len(payload) != record.size:
        raise BackupError(INVALID)
    return payload


def _write_private(path: Path, payload: bytes):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            if hasattr(os, 'fchmod'):
                os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def create_backup(root: Path, kind: str, target: str, payload: bytes, *, reason='save') -> Path:
    """Create a new payload plus durable sidecar before any target replacement."""
    target = _target(kind, target)
    if reason not in ('save', 'restore') or not isinstance(payload, bytes) or len(payload) > LIMITS[kind]:
        raise BackupError(INVALID)
    created = datetime.now(timezone.utc)
    stamp = created.strftime('%Y%m%dT%H%M%S.%fZ-')
    prefix = ('prompt-backup-' if kind == 'prompt' else '.env.setup-backup-')+stamp
    backup = sidecar = None
    sidecar_created = False
    try:
        directory = _directory(root, kind, create=True)
        fd, filename = tempfile.mkstemp(prefix=prefix, suffix='.txt' if kind == 'prompt' else '', dir=directory)
        backup = Path(filename)
        with os.fdopen(fd, 'wb') as stream:
            if hasattr(os, 'fchmod'):
                os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        sidecar = _metadata_path(directory, kind, backup.name)
        metadata = {'schema': SCHEMA, 'name': backup.name, 'kind': kind, 'target': target,
                    'created_at': created.isoformat(timespec='microseconds').replace('+00:00', 'Z'),
                    'time_source': 'application_utc', 'reason': reason,
                    'sha256': hashlib.sha256(payload).hexdigest(), 'size': len(payload)}
        _write_private(sidecar, (json.dumps(metadata, ensure_ascii=False, sort_keys=True)+'\n').encode('utf-8'))
        sidecar_created = True
        # Validate the exact newly created pair before returning it to a writer.
        if read_verified_backup(root, kind, target, backup.name) != payload:
            raise BackupError(INVALID)
        return backup
    except BaseException as exc:
        if backup is not None:
            backup.unlink(missing_ok=True)
        if sidecar_created:
            sidecar.unlink(missing_ok=True)
        if isinstance(exc, (OSError, BackupError)):
            raise BackupError('Unable to create backup safely') from None
        raise


def discard_created_backup(path: Path, kind: str):
    """Internal rollback of a pair just created by the caller, never retention."""
    path = Path(path)
    _metadata_path(path.parent, kind, path.name).unlink(missing_ok=True)
    path.unlink(missing_ok=True)
