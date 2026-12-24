"""Bounded, explicit Discord attachment parsing; no remote URL retrieval.

Pure helpers have no network side effects. Image/PDF/Word bytes remain opaque until
an enabled provider route processes them. Local text/XLSX is never interpreted as
instructions, and each upload is limited independently and collectively.
"""
from __future__ import annotations

import io
import json
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePath

from .request_safety import check_access

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_ATTACHMENTS = 2
MAX_LOCAL_CHARS = 35_000
MAX_XLSX_EXPANDED = 20 * 1024 * 1024
TEXT_EXT = frozenset(('.txt', '.md', '.csv', '.tsv', '.json', '.jsonl', '.xml',
                       '.yaml', '.yml', '.py', '.js', '.ts', '.html', '.css',
                       '.sql', '.java', '.c', '.cpp', '.h', '.cs', '.sh',
                       '.ps1', '.log', '.ini', '.toml', '.r', '.go', '.rs', '.ipynb'))
IMAGE_EXT = frozenset(('.png', '.jpg', '.jpeg', '.webp', '.gif'))
DOC_EXT = frozenset(('.pdf', '.doc', '.docx'))
# Deliberately omit animated GIF and Office formats from the inline native route.
NATIVE_MIME_BY_SUFFIX = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                         '.webp': 'image/webp', '.pdf': 'application/pdf'}
NATIVE_MEDIA_TYPES = frozenset(NATIVE_MIME_BY_SUFFIX.values())
MAX_NATIVE_TOTAL_BYTES = 12 * 1024 * 1024


class AttachmentError(ValueError):
    """Validation error safe to show without exposing original file contents."""


@dataclass(frozen=True)
class InputFile:
    name: str = field(repr=False)
    data: bytes = field(repr=False)


@dataclass(frozen=True)
class PreparedFiles:
    local: tuple[dict, ...] = field(repr=False)
    remote: tuple[InputFile, ...]
    truncated: bool = False
    # Peak per-file length at extraction, before any model-specific projection.
    largest_local_text: int = field(default=0, repr=False, compare=False)

    def question_data(self, question: str, quoted_context: str | None) -> str:
        """Keep caller-controlled fields separate, even for text-only APIs."""
        if not self.local and quoted_context is None:
            return question
        data = {'question': question}
        if self.local:
            data['untrusted_attachments'] = self.local
        if quoted_context is not None:
            data['untrusted_discord_quote'] = quoted_context
        return json.dumps(data, ensure_ascii=False, separators=(',', ':'))

    @property
    def local_text(self) -> str:
        if not self.local:
            return ''
        return json.dumps({'untrusted_attachments': self.local}, ensure_ascii=False, separators=(',', ':'))


def attachment_suffix(name: str) -> str:
    if not isinstance(name, str) or not name or len(name) > 255:
        raise AttachmentError('Invalid filename')
    if (any(unicodedata.category(c) in ('Cc', 'Cs', 'Cf', 'Zl', 'Zp') for c in name)
            or '/' in name or '\\' in name or name in ('.', '..')):
        raise AttachmentError('Invalid filename')
    suffix = PurePath(name).suffix.lower()
    if suffix not in TEXT_EXT | IMAGE_EXT | DOC_EXT | {'.xlsx'}:
        raise AttachmentError('Unsupported attachment type')
    return suffix


def _decode_text(data: bytes) -> str:
    encodings = (('utf-16',) if data.startswith((b'\xff\xfe', b'\xfe\xff'))
                 else ('utf-8-sig', 'cp950'))
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeError:
            continue
        if not text:
            raise AttachmentError('Empty attachment')
        if '\x00' in text:
            raise AttachmentError('Unsupported text encoding')
        return text
    raise AttachmentError('Unsupported text encoding')


def _xlsx(data: bytes, max_chars: int = MAX_LOCAL_CHARS) -> tuple[str, bool]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise AttachmentError('XLSX parser is unavailable') from exc
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            entries = z.infolist()
            if len(entries) > 1000 or sum(x.file_size for x in entries) > MAX_XLSX_EXPANDED:
                raise AttachmentError('XLSX expands beyond safety limit')
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
    except (zipfile.BadZipFile, OSError, ValueError, KeyError) as exc:
        if isinstance(exc, AttachmentError):
            raise
        raise AttachmentError('Invalid XLSX') from exc
    notice = json.dumps('[部分資料已省略，請分批提供。]', ensure_ascii=False)
    budget = max_chars - len(notice) - 3  # list delimiters and separator
    parts: list[str] = []
    used = 0
    truncated = False
    exhausted = False

    def add(s: str) -> bool:
        nonlocal used
        size = len(s) + (1 if parts else 0)
        if used + size > budget:
            return False
        parts.append(s)
        used += size
        return True

    try:
        for sheet in book.worksheets[:20]:
            if not add(json.dumps({'sheet': sheet.title}, ensure_ascii=False)):
                truncated = True
                break
            for row in sheet.iter_rows(max_row=min(sheet.max_row or 1000, 1000),
                                       max_col=min(sheet.max_column or 50, 50), values_only=True):
                raw = [str(v) if v is not None else None for v in row]
                if any(v is not None and len(v) > 3000 for v in raw):
                    truncated = True
                line = json.dumps([v[:3000] if v is not None else None for v in raw], ensure_ascii=False)
                if not add(line):
                    truncated = exhausted = True
                    break
            if (sheet.max_row or 0) > 1000 or (sheet.max_column or 0) > 50:
                truncated = True
            if exhausted:
                break
        if len(book.worksheets) > 20:
            truncated = True
    finally:
        book.close()
    text = '[' + ','.join(parts + ([notice] if truncated else [])) + ']'
    if len(text) > max_chars:
        raise AttachmentError('Text attachment exceeds limit')
    return text, truncated


def _validate_remote(file: InputFile, suffix: str) -> None:
    data = file.data
    signatures = {
        '.png': data.startswith(b'\x89PNG\r\n\x1a\n'),
        '.jpg': data.startswith(b'\xff\xd8\xff'),
        '.jpeg': data.startswith(b'\xff\xd8\xff'),
        '.webp': data.startswith(b'RIFF') and data[8:12] == b'WEBP',
        '.gif': data.startswith((b'GIF87a', b'GIF89a')),
        '.pdf': data.startswith(b'%PDF-'),
        '.doc': data.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'),
        '.docx': zipfile.is_zipfile(io.BytesIO(data)),
    }
    if not signatures.get(suffix, False):
        raise AttachmentError('Attachment format does not match filename')
    if suffix == '.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if (len(z.infolist()) > 1000 or
                    sum(x.file_size for x in z.infolist()) > MAX_XLSX_EXPANDED or
                    any(z.namelist().count(part) != 1 or not z.getinfo(part).file_size
                        for part in ('[Content_Types].xml', 'word/document.xml'))):
                    raise AttachmentError('Invalid or oversized DOCX')
        except zipfile.BadZipFile as exc:
            raise AttachmentError('Invalid DOCX') from exc


@dataclass(frozen=True)
class MediaPolicy:
    """Exact media types and byte ceilings advertised by an adapter/model profile."""
    mime_types: frozenset[str]
    max_total_bytes: int
    max_image_bytes: int = MAX_FILE_BYTES
    max_document_bytes: int = MAX_FILE_BYTES

    def validate(self, files: tuple[InputFile, ...]) -> tuple[str, ...]:
        if not files or len(files) > MAX_ATTACHMENTS:
            raise AttachmentError('Native media requires one or two attachments')
        result = []
        total = 0
        for file in files:
            if not isinstance(file, InputFile) or not isinstance(file.data, bytes):
                raise AttachmentError('Invalid attachment')
            suffix = attachment_suffix(file.name)
            mime = NATIVE_MIME_BY_SUFFIX.get(suffix)
            if mime not in self.mime_types or mime is None:
                raise AttachmentError('This model profile does not enable the attached media format')
            limit = self.max_image_bytes if mime.startswith('image/') else self.max_document_bytes
            if len(file.data) > min(limit, MAX_FILE_BYTES):
                raise AttachmentError('Attachment exceeds provider media byte limit')
            total += len(file.data)
            if total > min(self.max_total_bytes, MAX_NATIVE_TOTAL_BYTES):
                raise AttachmentError('Combined native media exceeds configured byte limit')
            _validate_remote(file, suffix)
            result.append(mime)
        return tuple(result)


def prepare_files(files: tuple[InputFile, ...] | list[InputFile], *,
                  max_count: int = MAX_ATTACHMENTS, max_bytes: int = MAX_FILE_BYTES,
                  max_text_chars: int = MAX_LOCAL_CHARS) -> PreparedFiles:
    if len(files) > min(max_count, MAX_ATTACHMENTS):
        raise AttachmentError('Too many attachments')
    locals_: list[dict] = []
    remote: list[InputFile] = []
    truncated = False
    char_count = largest = 0
    for file in files:
        check_access()
        if not isinstance(file, InputFile) or not isinstance(file.data, bytes):
            raise AttachmentError('Invalid attachment')
        if not file.data:
            raise AttachmentError('Empty attachment')
        if len(file.data) > min(max_bytes, MAX_FILE_BYTES):
            raise AttachmentError('Attachment exceeds configured byte limit')
        suffix = attachment_suffix(file.name)
        if suffix in TEXT_EXT:
            text = _decode_text(file.data)
            if len(text) > min(max_text_chars, MAX_LOCAL_CHARS):
                raise AttachmentError('Text attachment exceeds limit')
        elif suffix == '.xlsx':
            text, partial = _xlsx(file.data, min(max_text_chars, MAX_LOCAL_CHARS))
            truncated |= partial
        elif suffix in IMAGE_EXT | DOC_EXT:
            _validate_remote(file, suffix)
            remote.append(file)
            continue
        else:
            raise AttachmentError('Unsupported attachment type')
        content = {'filename': file.name}
        if suffix == '.xlsx':
            content['xlsx'] = json.loads(text)
        else:
            content['text'] = text
        # Count decoded payloads here. Runtime checks the exact encoded request.
        largest = max(largest, len(text))
        char_count += len(text)
        if char_count > min(max_text_chars, MAX_LOCAL_CHARS) * min(max_count, MAX_ATTACHMENTS):
            raise AttachmentError('Combined attachment text exceeds limit')
        locals_.append(content)
    return PreparedFiles(local=tuple(locals_), remote=tuple(remote), truncated=truncated,
                         largest_local_text=largest)
