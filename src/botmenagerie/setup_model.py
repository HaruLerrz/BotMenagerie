"""Offline setup document model shared by future GUI, TUI and CLI frontends."""
from __future__ import annotations

import io
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import MappingProxyType
from pathlib import Path

from dotenv.parser import parse_stream
from .setup_backups import BackupError, create_backup, discard_created_backup, is_unsafe_link


class SetupError(ValueError):
    """Sanitized setup error: never include input values or private paths."""


LIMIT = 1_000_000
BOM = b'\xef\xbb\xbf'
KEY = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
SECRET_KEYS = frozenset({'DISCORD_TOKEN', 'API_KEY'})


@dataclass(frozen=True)
class FieldSpec:
    key: str
    section: str
    default: str
    kind: str
    help: str
    secret: bool


def template_bytes() -> bytes:
    return files('botmenagerie').joinpath('setup_template.env').read_bytes()


def _assignment(line: str) -> tuple[str, str] | None:
    if not line.strip() or line.lstrip().startswith('#'):
        return None
    parsed = list(parse_stream(io.StringIO(line + '\n')))
    if (len(parsed) != 1 or parsed[0].error or parsed[0].key is None
            or parsed[0].value is None or not KEY.fullmatch(parsed[0].key)
            or '$' in line):
        raise SetupError('Unsupported dotenv syntax or expansion')
    return parsed[0].key, parsed[0].value


def field_specs(payload: bytes | None = None, *, secret_keys: frozenset[str] = SECRET_KEYS) -> tuple[FieldSpec, ...]:
    doc = EnvDocument(template_bytes() if payload is None else payload)
    section, notes, specs = '', [], []
    for line in doc.lines:
        heading = re.match(r'^#\s*─+\s*\d+\s*\|\s*(.*?)\s*─+\s*$', line)
        if heading:
            section, notes = heading[1], []
            continue
        if line.lstrip().startswith('#'):
            notes.append(line.lstrip()[1:].strip())
            continue
        item = _assignment(line)
        if item is None:
            continue
        key, default = item
        secret = key in secret_keys
        kind = ('secret' if secret else 'guilds' if key == 'GUILDS_JSON'
                else 'json' if key.endswith('_JSON') else 'boolean' if default in ('true', 'false')
                else 'integer' if re.fullmatch(r'\d+', default) else 'path' if key in ('PROMPT_FILE', 'DATA_DIR')
                else 'text')
        specs.append(FieldSpec(key, section, default, kind, '\n'.join(notes), secret))
        notes = []
    if not specs or any(not field.section for field in specs):
        raise SetupError('Invalid setup template')
    return tuple(specs)


@cache
def behavior_defaults():
    """Only actual defaults, never credentials, sample identifiers or placeholders."""
    return MappingProxyType({
        f.key: f.default for f in field_specs()
        if not f.secret and f.key not in ('OWNER_USER_ID', 'MODEL') and not f.default.startswith('replace_')
    })


class FieldError(SetupError):
    """Only a formal field key and fixed correction text may reach a frontend."""

    def __init__(self, key, guidance):
        self.key = key
        self.guidance = guidance
        super().__init__(f'{key} — {guidance[1]}')


def _encode(key: str, value: str) -> str:
    if not KEY.fullmatch(key) or not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value) or '$' in value:
        raise SetupError('Unsupported setting value')
    # Use a quoted literal rather than expansion or an inline comment.
    line = key + "='" + value.replace('\\', '\\\\').replace("'", "\\'") + "'"
    if _assignment(line) != (key, value):
        raise SetupError('Setting cannot be represented safely')
    return line


class EnvDocument:
    def __init__(self, payload: bytes):
        if len(payload) > LIMIT or b'\x00' in payload:
            raise SetupError('Invalid or oversized environment file')
        try:
            text = payload.decode('utf-8-sig')
        except UnicodeError:
            raise SetupError('Expected UTF-8 environment file') from None
        if '\r' in text.replace('\r\n', '') or ('\r\n' in text and '\n' in text.replace('\r\n', '')):
            raise SetupError('Mixed or unsupported line endings')
        self.original = payload
        self.bom = BOM if payload.startswith(BOM) else b''
        self.newline = '\r\n' if '\r\n' in text else '\n'
        self.trailing = text.endswith(self.newline)
        self.lines = text.split(self.newline) if text else []
        if self.trailing:
            self.lines.pop()
        self._values: dict[str, str] = {}
        self._indices: dict[str, int] = {}
        for index, line in enumerate(self.lines):
            item = _assignment(line)
            if item is None:
                continue
            key, value = item
            if key in self._values:
                raise SetupError('Duplicate environment key')
            self._values[key], self._indices[key] = value, index

    def values(self) -> dict[str, str]:
        return dict(self._values)

    def stage(self, changes: dict[str, str], *, allowed: set[str] | None = None) -> bytes:
        if not changes:
            return self.original
        allowed = {f.key for f in field_specs()} if allowed is None else allowed
        lines = list(self.lines)
        expected = self.values()
        for key, value in changes.items():
            if key not in allowed:
                raise SetupError('Unknown editable setting')
            if key in expected and expected[key] == value:
                continue
            line = _encode(key, value)
            if key in self._indices:
                lines[self._indices[key]] = line
            else:
                lines.append(line)
            expected[key] = value
        if expected == self._values:
            return self.original
        result = self.bom + (self.newline.join(lines) + (self.newline if self.trailing or not self.lines else '')).encode('utf-8')
        if EnvDocument(result).values() != expected:
            raise SetupError('Setting preservation check failed')
        return result

    def changed_keys(self, staged: bytes) -> tuple[str, ...]:
        """Safe preview: keys only, no raw settings (including unknown secrets)."""
        after = EnvDocument(staged).values()
        return tuple(sorted(k for k in self._values.keys() | after.keys() if self._values.get(k) != after.get(k)))


def _read(path: Path) -> bytes | None:
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(mode) or path.stat().st_size > LIMIT:
        raise SetupError('Expected regular environment file')
    return path.read_bytes()


def _private_temp(parent: Path, prefix: str, payload: bytes) -> Path:
    fd, name = tempfile.mkstemp(prefix=prefix, dir=parent)
    path = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            if hasattr(os, 'fchmod'):
                os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def read_env(path: Path) -> EnvDocument | None:
    try:
        payload = _read(path)
        return None if payload is None else EnvDocument(payload)
    except OSError:
        raise SetupError('Unable to read environment file') from None


def save_env(path: Path, staged: bytes, *, original: bytes | None, apply: bool = False,
             reason: str = 'save') -> Path | None:
    """Explicit single-file save. Compare snapshot, private backup, atomic replace.

    The compare is optimistic; callers must avoid other concurrent writers.
    POSIX mode 0600; on Windows ACLs follow the destination directory.
    """
    EnvDocument(staged)
    pending = None
    try:
        if path.name != '.env' or is_unsafe_link(path.parent) or not path.parent.is_dir():
            raise SetupError('Expected .env in a regular profile directory')
        if _read(path) != original:
            raise SetupError('Environment changed since import')
        if not apply or original == staged:
            return None
        pending = _private_temp(path.parent, '.env.setup-pending-', staged)
        if _read(path) != original:
            raise SetupError('Environment changed since import')
        if original is None:
            # Exclusive creation prevents silently replacing a newly created profile.
            os.link(pending, path)
            return None
        backup = create_backup(path.parent, 'env', '.env', original, reason=reason)
        try:
            if _read(path) != original:
                raise SetupError('Environment changed since import')
            os.replace(pending, path)
            return backup
        except BaseException:
            discard_created_backup(backup, 'env')
            raise
    except BackupError as exc:
        raise SetupError(str(exc)) from None
    except OSError:
        raise SetupError('Unable to save environment file safely') from None
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
