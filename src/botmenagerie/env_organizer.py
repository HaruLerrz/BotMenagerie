"""Opt-in repository .env formatting using the local .env.example catalog.

This repository-checkout workflow requires both files in the supplied directory;
it does not fall back to packaged templates for wheel-installed profiles.
No credentials are printed or values changed.

Reordering variable expansions or multiline assignments may change dotenv/Compose
semantics, so those cases are deliberately rejected rather than guessed.
"""
from __future__ import annotations

import io
import os
import re
import tempfile
from pathlib import Path

from dotenv.parser import parse_stream


class EnvFormatError(ValueError):
    pass


OTHER = '# ── Other existing settings (preserved) ──'
NOTES = '# ── Existing administrator notes (preserved) ──'
KEY = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def _parse(text: str):
    values, comments = {}, []
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.lstrip().startswith('#'):
            comments.append(line)
            continue
        items = list(parse_stream(io.StringIO(line + '\n')))
        if (len(items) != 1 or items[0].error or items[0].key is None
                or items[0].value is None or not KEY.fullmatch(items[0].key)
                or '$' in line):
            raise EnvFormatError('Unsupported dotenv syntax or expansion; no changes made')
        key = items[0].key
        if key in values:
            raise EnvFormatError('Duplicate environment key; no changes made')
        values[key] = line
    return values, comments


def organize(original: str, template: str) -> str:
    """Preserve every original assignment verbatim; missing settings remain comments."""
    current, notes = _parse(original)
    expected, template_comments = _parse(template)
    if not expected:
        raise EnvFormatError('Environment template is empty')
    generated = set(template_comments) | {OTHER, NOTES} | {'# ' + line for line in expected.values()}
    notes = [line for line in notes if line not in generated]
    output = []
    for line in template.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            output.append(line)
        else:
            key = line.split('=', 1)[0].strip()
            if key not in expected:
                raise EnvFormatError('Unexpected template assignment')
            output.append(current.pop(key, '# ' + line))
    if current:
        output.extend(['', OTHER, *current.values()])
    if notes:
        output.extend(['', NOTES, *notes])
    newline = '\r\n' if '\r\n' in original else '\n'
    result = newline.join(output).rstrip('\r\n') + newline
    # Compare decoded assignments as well as literal lines, ignoring comments/order.
    before, _ = _parse(original)
    after, _ = _parse(result)
    if before != after:
        raise EnvFormatError('Assignment preservation check failed')
    return result


def _private_write(directory: Path, prefix: str, data: bytes) -> Path:
    fd, name = tempfile.mkstemp(dir=directory, prefix=prefix)
    path = Path(name)
    try:
        with os.fdopen(fd, 'wb') as f:
            if hasattr(os, 'fchmod'):
                os.fchmod(f.fileno(), 0o600)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        return path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def organize_file(root: Path, *, apply: bool = False) -> tuple[bool, Path | None]:
    path, template = root / '.env', root / '.env.example'
    if any(p.is_symlink() or not p.is_file() for p in (path, template)):
        raise EnvFormatError(
            'organize-env requires regular .env and .env.example files in the current directory '
            '(repository-checkout workflow); init-created wheel profiles have no .env.example. '
            'Use the setup wizard for installed profiles; no changes made'
        )
    try:
        original = path.read_bytes()
        if len(original) > 1_000_000 or b'\x00' in original:
            raise EnvFormatError('Environment file too large or invalid')
        bom = b'\xef\xbb\xbf' if original.startswith(b'\xef\xbb\xbf') else b''
        result = bom + organize(original.decode('utf-8-sig'), template.read_text(encoding='utf-8')).encode('utf-8')
    except UnicodeError:
        raise EnvFormatError('Expected UTF-8 text; no changes made') from None
    if not apply or original == result:
        return original != result, None
    # Both filenames are covered by .env.* in Git and Docker ignore files.
    backup = _private_write(root, '.env.backup-', original)
    pending = _private_write(root, '.env.pending-', result)
    try:
        if path.is_symlink() or path.read_bytes() != original:
            raise EnvFormatError('Environment changed during formatting; no replacement made')
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)
    return True, backup
