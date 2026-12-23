"""Extract provider-returned search metadata without inventing source links."""
from __future__ import annotations
import json
import re
from urllib.parse import urlsplit

YOUTUBE = re.compile(r'https?://(?:www\.|m\.)?(?:youtube\.com/|youtu\.be/)', re.I)


def web_requested(mode: str, text: str) -> bool:
    """Only an explicit request starts a search. Auto may offer a tool later."""
    if mode not in ('auto', 'on', 'off'):
        raise ValueError('Invalid web mode')
    return mode == 'on'


def search_evidence(detail: dict) -> tuple[tuple[str, ...], str, int]:
    po = detail.get('promptObject')
    if 'promptObject' in detail and not isinstance(po, dict):
        return (), 'unexpected_type', 0
    if po is None or 'searchContentList' not in po:
        return (), 'missing', 0
    entries = po['searchContentList']
    if not isinstance(entries, list):
        return (), 'unexpected_type', 0
    sources: list[str] = []
    for item in entries:
        candidates = ([item] if isinstance(item, str) else
                      [item.get(k) for k in ('url', 'link', 'sourceUrl', 'sourceURL', 'href')]
                      if isinstance(item, dict) else [])
        for raw in candidates:
            if not isinstance(raw, str) or len(raw) > 2048 or not re.fullmatch(r'https?://[^\s<>]+', raw):
                continue
            try:
                parsed = urlsplit(raw)
                if (parsed.scheme not in ('https', 'http') or not parsed.hostname
                        or parsed.username is not None or parsed.password is not None
                        or parsed.port == 0 or '\\' in raw or any(ord(c) < 32 for c in raw)):
                    continue
            except ValueError:
                continue
            if raw not in sources:
                sources.append(raw)
            break
    status = 'urls_present' if sources else ('entries_without_urls' if entries else 'empty')
    return tuple(sources[:10]), status, len(entries)


def evidence_json(sources: tuple[str, ...], status: str, entries: int) -> bytes:
    return json.dumps({'requested': True, 'status': status, 'entries': entries,
                       'urls': list(sources)}, ensure_ascii=False, indent=2).encode('utf-8')
