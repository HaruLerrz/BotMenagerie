"""Opt-in provider-neutral prose normalization and Discord display formatting.

JSON mode never passes through this module's text transformations. Fenced and
inline code, URLs and Discord entities are treated as literal data.
"""
from __future__ import annotations

import json
import re

LOCALES = {'none': None, 'zh-TW': 's2twp'}
_FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')
_LITERAL = (r'(?<!`)(?P<ticks>`+)(?!`)[\s\S]*?(?:(?<!`)(?P=ticks)(?!`)|\Z)'
            r'|(?i:https?://)[^\s<>]+|<(?:@!?|@&|#)\d+>|<a?:[\w~]+:\d+>')
_TW_CHANNEL = re.compile(r'頻道里(?=$|[\s，。！？、；：…,.!?;:]|的|聊天|討論|提問|發言|回答|顯示|傳送)')


def parse_locale(raw: str) -> str:
    if raw not in LOCALES:
        raise ValueError('OUTPUT_LOCALE must be none or zh-TW')
    return raw


def _literal(value):
    return (isinstance(value, str) and 1 <= len(value) <= 64 and bool(value.strip())
            and all(ord(c) >= 32 and ord(c) != 127 for c in value))


def parse_terms(raw: str) -> tuple[tuple[str, str], ...]:
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError
            result[key] = value
        return result
    try:
        if len(raw) > 8192:
            raise ValueError
        data = json.loads(raw, object_pairs_hook=unique)
        if (not isinstance(data, dict) or len(data) > 32
                or any(not _literal(k) or not _literal(v) for k, v in data.items())):
            raise ValueError
        # Prevent chains/cycles: a canonical output must stay canonical on a second pass.
        if any(v in data and data[v] != v for v in data.values()):
            raise ValueError
        return tuple(data.items())
    except (ValueError, TypeError, RecursionError):
        raise ValueError('OUTPUT_TERMS_JSON must be an object of at most 32 literal-to-canonical text pairs (1..64 chars, no chains)') from None


def parse_emoji(raw: str, key: str) -> tuple[str, ...]:
    try:
        if len(raw) > 2048:
            raise ValueError
        data = json.loads(raw)
        if (not isinstance(data, list) or len(data) > 16
                or any(not _literal(v) or len(v) > 16 or any(c.isspace() for c in v)
                       for v in data) or len(data) != len(set(data))):
            raise ValueError
        return tuple(data)
    except (ValueError, TypeError, RecursionError):
        raise ValueError(f'{key} must be a list of at most 16 unique nonblank literal strings (1..16 chars)') from None


def _load_converter(locale):
    if locale == 'none':
        return None
    try:
        from opencc import OpenCC
        return OpenCC(LOCALES[locale]).convert
    except (ImportError, OSError, ValueError, KeyError) as exc:
        raise ValueError('OpenCC initialization failed; reinstall the project dependencies or set OUTPUT_LOCALE=none') from exc


def _closing(line, opening):
    m = _FENCE.match(line.rstrip('\r\n'))
    return bool(m and m[1][0] == opening[0] and len(m[1]) >= len(opening) and not m[2].strip())


def fenced_parts(text: str):
    """Yield (fenced, original text, unfinished delimiter or None)."""
    pending, opening = [], None
    for line in text.splitlines(keepends=True):
        if opening:
            pending.append(line)
            if _closing(line, opening):
                yield True, ''.join(pending), None
                pending, opening = [], None
        else:
            m = _FENCE.match(line.rstrip('\r\n'))
            if m:
                if pending:
                    yield False, ''.join(pending), None
                pending, opening = [line], m[1]
            else:
                pending.append(line)
    if pending:
        yield opening is not None, ''.join(pending), opening


def _term_pattern(term):
    # A short ASCII name must not split unrelated words (e.g. Ann in Annual).
    return ((r'(?<![A-Za-z0-9_])' if re.match(r'[A-Za-z0-9_]', term) else '')
            + re.escape(term)
            + (r'(?![A-Za-z0-9_])' if re.search(r'[A-Za-z0-9_]$', term) else ''))


class TextNormalizer:
    def __init__(self, cfg):
        self.locale = parse_locale(cfg.output_locale)
        self.converter = _load_converter(self.locale)
        self.cleanup = cfg.prose_cleanup_enabled
        self.collapse = tuple(sorted(cfg.collapse_emoji, key=len, reverse=True))
        self.remove = tuple(sorted(cfg.remove_emoji, key=len, reverse=True))
        self.terms = dict(cfg.output_terms)
        # Preserve both literal inputs and their canonical outputs; the official name wins.
        for term in tuple(self.terms.values()):
            self.terms.setdefault(term, term)
        self.terms[cfg.bot_name] = cfg.bot_name
        self.active = bool(self.converter or self.cleanup or cfg.output_terms)
        patterns = '|'.join(_term_pattern(t) for t in sorted(self.terms, key=len, reverse=True))
        self.protected = re.compile(_LITERAL + (r'|(?P<term>' + patterns + ')' if patterns else ''))

    def _convert(self, segment):
        if self.converter:
            segment = self.converter(segment)
            if self.locale == 'zh-TW':
                segment = _TW_CHANNEL.sub('頻道裡', segment)
        if self.cleanup:
            segment = re.sub(r'(對不起|对不起)\1+', r'\1', segment)
            segment = re.sub(r'(?:[!！]){3,}', '！' if self.locale == 'zh-TW' else '!', segment)
            for emoji in self.collapse:
                segment = re.sub(r'(?:' + re.escape(emoji) + r'[ \t]*){2,}',
                                 lambda _: emoji, segment)
            for emoji in self.remove:
                segment = re.sub(r'(?:' + re.escape(emoji) + r'[ \t]*)+', '', segment)
        return segment

    def _prose(self, text):
        parts, start = [], 0
        for match in self.protected.finditer(text):
            parts.append(self._convert(text[start:match.start()]))
            literal = match.group(0)
            parts.append(self.terms[literal] if match.groupdict().get('term') is not None else literal)
            start = match.end()
        parts.append(self._convert(text[start:]))
        return ''.join(parts)

    def normalize(self, text: str, *, json_output=False) -> str:
        if json_output or not self.active or not isinstance(text, str):
            return text
        # A model can also return a whole JSON document in ordinary text mode.
        if text.lstrip().startswith(('{', '[')):
            try:
                if isinstance(json.loads(text), (dict, list)):
                    return text
            except (ValueError, RecursionError):
                pass
        result = ''.join(part if fenced else self._prose(part)
                         for fenced, part, _ in fenced_parts(text))
        # A cleanup-only reply must not turn a previously nonempty answer into an empty message.
        return result if result.strip() else text


def _cells(line):
    text = line.strip()
    if '|' not in text or text.startswith('>') or line.startswith(('    ', '\t')):
        return None
    if text.startswith('|'):
        text = text[1:]
    if text.endswith('|') and not text.endswith(r'\|'):
        text = text[:-1]
    parts, buf, ticks, pos = [], [], 0, 0
    while pos < len(text):
        ch = text[pos]
        if ch == '\\' and pos + 1 < len(text):
            buf.extend(text[pos:pos+2]); pos += 2; continue
        if ch == '`':
            end = pos + 1
            while end < len(text) and text[end] == '`':
                end += 1
            n = end - pos
            if not ticks:
                ticks = n
            elif ticks == n:
                ticks = 0
            buf.append(text[pos:end]); pos = end; continue
        if ch == '|' and not ticks:
            parts.append(''.join(buf).strip()); buf = []
        else:
            buf.append(ch)
        pos += 1
    parts.append(''.join(buf).strip())
    return parts if len(parts) >= 2 and not ticks else None


def _table_prose(text, *, locale):
    lines = text.splitlines(keepends=True)
    result, pos = [], 0
    blank, field, sep = ('（空白）', '欄位', '：') if locale == 'zh-TW' else ('(empty)', 'Field', ': ')
    while pos < len(lines):
        headers = _cells(lines[pos])
        separator = _cells(lines[pos+1]) if pos+1 < len(lines) else None
        if (headers and separator and len(headers) == len(separator)
                and all(re.fullmatch(r':?-{3,}:?', c) for c in separator)):
            end, rows = pos + 2, []
            while end < len(lines):
                row = _cells(lines[end])
                if row is None or len(row) != len(headers):
                    break
                rows.append(row); end += 1
            if rows:
                # Keep the first-column label too, so conversion loses no table fields.
                for row in rows:
                    result.append('- ' + (headers[0] or field) + sep + (row[0] or blank) + '\n')
                    result.extend('  - ' + (h or field) + sep + (v or blank) + '\n'
                                  for h, v in zip(headers[1:], row[1:]))
                result.append('\n'); pos = end; continue
        result.append(lines[pos]); pos += 1
    return ''.join(result)


def discord_tables(text: str, *, locale='none') -> str:
    return ''.join(part if fenced else _table_prose(part, locale=locale)
                   for fenced, part, _ in fenced_parts(text))


def split_discord(text: str, limit: int, max_parts: int) -> list[str] | None:
    """Split at safe line/fence boundaries; attachment fallback preserves original."""
    units = lambda s: len(s.encode('utf-16-le')) // 2
    atoms = []
    for fenced, part, unfinished in fenced_parts(text):
        if fenced:
            if unfinished:
                part += ('' if part.endswith('\n') else '\n') + unfinished
            atoms.append(part)
        else:
            # Keep multiline inline spans and any remaining complex pipe tables intact.
            if '|' in part or any('\n' in m.group() for m in re.finditer(r'(?<!`)(`+)(?!`)[\s\S]*?(?:(?<!`)\1(?!`)|\Z)', part)):
                atoms.append(part)
            else:
                atoms.extend(part.splitlines(keepends=True))
    chunks, current = [], ''
    for atom in atoms:
        if units(atom) > limit:
            return None
        if units(current + atom) > limit:
            chunks.append(current); current = ''
        current += atom
    if current:
        chunks.append(current)
    return chunks if chunks and len(chunks) <= max_parts else None
