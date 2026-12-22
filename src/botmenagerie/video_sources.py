"""Optional public YouTube evidence. No prompts, OAuth, browser headers or URL fetching."""
from __future__ import annotations

import asyncio
import json
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import httpx

from .request_safety import check_access
from .usage_meter import Call

ID = re.compile(r'[A-Za-z0-9_-]{11}')
ENDPOINT = 'https://youtube.googleapis.com/youtube/v3/videos'
MAX_LOCAL = 512 * 1024
MAX_PUBLIC = 96 * 1024


def video_id(url: str) -> str | None:
    """The caller has already identified a current, literal YouTube destination."""
    if not url.isascii() or re.search(r'[\x00-\x20\x7f\\]', url):
        return None
    try:
        parts = urlsplit(url)
        query = parse_qsl(parts.query, keep_blank_values=True, max_num_fields=32, errors='strict')
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https'):
        return None
    host = parts.netloc.lower()
    values = [v for k, v in query if k == 'v']
    path = parts.path
    if host in ('youtu.be', 'www.youtu.be', 'm.youtu.be') and not values:
        candidate = path[1:].removesuffix('/')
    elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com'):
        if path == '/watch' and len(values) == 1:
            candidate = values[0]
        elif not values and re.fullmatch(r'/(shorts|live|embed)/[^/]+/?', path):
            candidate = path.split('/')[2]
        else:
            return None
    else:
        return None
    return candidate if ID.fullmatch(candidate) else None


def destinations(urls) -> tuple[str | None, ...]:
    # Retain an anonymous position for an unrecognised destination. No ID guessing.
    result = []
    for url in urls:
        key = video_id(url)
        if key is None or key not in result:
            result.append(key)
    return tuple(result)


# Only literal destinations admitted by the original Markdown parser may
# reach media detection. Never re-parse a label or quoted text as a target.
_VIDEO_URL = re.compile(
    r'(?:(?:https?:)?//(?:[^\s/@<>?#]{1,255}@)?|(?<![a-z0-9_.-]))'
    r'(?:[a-z0-9_-]{1,63}\.){0,20}(?:youtu\.be|youtube(?:-nocookie)?\.com)\.?(?::[0-9]{1,5})?/',
    re.I | re.ASCII)
_CLOSING = {'(': ')', '[': ']', '{': '}'}


def _mask_media(text):
    """Mask non-target references, including ports and balanced URL queries.

    Stop before Markdown delimiters and neighbouring prose. This recogniser
    can only remove a navigation target, never authorise one.
    """
    kept = []
    cursor = 0
    for host in _VIDEO_URL.finditer(text):
        if host.start() < cursor:
            continue
        kept.extend((text[cursor:host.start()], '…'))
        cursor = host.end()
        closing = []
        query = False
        suffix = None
        while cursor < len(text):
            char = text[cursor]
            if char.isspace() or char in '<>"\\`':
                break
            if char in '?#':
                query = True
            # Non-ASCII prose may touch the URL. A later literal video ID
            # proves that such text was still inside a query parameter.
            if query and char in '?&' and text.startswith('v=', cursor + 1) and ID.match(text, cursor + 3):
                suffix = None
            if not char.isascii():
                if not query:
                    break
                if suffix is None:
                    suffix = cursor
            if char in _CLOSING:
                closing.append(_CLOSING[char])
            elif char in ')]}':
                if not closing or closing.pop() != char:
                    break
            cursor += 1
        if suffix is not None:
            cursor = suffix
    kept.append(text[cursor:])
    return ''.join(kept)


def model_text(text, targets=()):
    """Project the current question's url_spans onto the model-facing copy.

    A quote, attachment or history message never receives permission to add
    a target. Keep ordinary prose, Markdown labels and unrelated web links.
    """
    parts = []
    cursor = 0
    seen = set()
    for start, _, url in targets:
        parts.append(_mask_media(text[cursor:start]))
        key = video_id(url)
        path = url.split('/', 3)[-1]
        if key:
            # A single canonical destination carries no tracking parameters,
            # embedded videos or misleading start times into media detection.
            parts.append('https://youtu.be/' + key if key not in seen else '…')
            seen.add(key)
        elif _VIDEO_URL.search(path) or '%' in path or path.count('v=') > 1:
            parts.append('…')
        else:
            # Keep the existing route for an unresolved direct destination.
            # Unknown IDs are never used to look up evidence.
            parts.append(url)
        cursor = start + len(url)
    parts.append(_mask_media(text[cursor:]))
    return ''.join(parts)


@dataclass(frozen=True, repr=False)
class Source:
    video: dict = field(default_factory=dict)
    transcript: dict = field(default_factory=dict)
    issue: str = ''
    online: bool = False


def _object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('Ambiguous JSON')
    return value


def decode_object(data: bytes) -> dict:
    value = json.loads(data.decode('utf-8-sig'), object_pairs_hook=_object)
    if not isinstance(value, dict):
        raise ValueError('Expected an object')
    return value


def _public(video, key):
    return (isinstance(video, dict) and video.get('id') == key and
            isinstance(video.get('status'), dict) and video['status'].get('privacyStatus') == 'public')


def _archive(directory: str, key: str) -> Source:
    """One operator-managed public export per ID. Never resolve a field as a path."""
    base = Path(directory)
    if not base.is_absolute() or '..' in base.parts or directory.startswith(('\\\\', '//')):
        return Source(issue='invalid')
    path = base / (key + '.json')
    try:
        check_access()
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_size > MAX_LOCAL
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return Source(issue='invalid')
        check_access()
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as fp:
            if not os.path.samestat(info, os.fstat(fp.fileno())):
                return Source(issue='invalid')
            check_access()
            raw = fp.read(MAX_LOCAL + 1)
        if len(raw) > MAX_LOCAL:
            return Source(issue='invalid')
        record = decode_object(raw)
    except FileNotFoundError:
        return Source()
    except (ValueError, OSError, RecursionError):
        return Source(issue='invalid')
    video = record.get('video', record)
    if not _public(video, key):
        return Source(issue='mismatch')
    # 'transcript' is a local, operator-attested sidecar, never a vendor field.
    transcript = record.get('transcript') if 'video' in record else None
    if transcript is None:
        return Source(video)
    if not isinstance(transcript, dict) or transcript.get('videoId') != key:
        return Source(video, issue='mismatch')
    return Source(video, transcript)


async def local_source(key: str) -> Source:
    directory = os.environ.get('YOUTUBE_EVIDENCE_DIR')
    if not directory or not ID.fullmatch(key):
        return Source()
    check_access()
    try:
        async with asyncio.timeout(2):
            return await asyncio.to_thread(_archive, directory, key)
    except TimeoutError:
        return Source(issue='timeout')
    finally:
        check_access()


async def _receive(transport, request):
    check_access()
    response = await transport.handle_async_request(request)
    try:
        check_access()
        headers = response.headers
        if (response.status_code != 200 or headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json'
                or headers.get('content-encoding', 'identity').lower() != 'identity'
                or int(headers.get('content-length', '0')) > MAX_PUBLIC):
            raise ValueError('Unexpected video response')
        data = bytearray()
        # MockTransport may already have buffered its body.
        if response.is_stream_consumed:
            data.extend(response.content)
        else:
            async for chunk in response.aiter_raw():
                check_access()
                if len(data) + len(chunk) > MAX_PUBLIC:
                    raise ValueError('Oversize video response')
                data.extend(chunk)
        if len(data) > MAX_PUBLIC:
            raise ValueError('Oversize video response')
        return decode_object(bytes(data))
    finally:
        await response.aclose()


async def public_sources(keys: tuple[str, ...], ledger) -> dict[str, Source]:
    """At most one quota-bearing videos.list attempt, strictly opt-in."""
    if not keys or len(keys) > 3 or not all(ID.fullmatch(k) for k in keys):
        return {}
    if os.environ.get('YOUTUBE_PUBLIC_METADATA') != 'true':
        return {}
    token = os.environ.get('YOUTUBE_DATA_API_KEY', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', token):
        return {k: Source(issue='disabled') for k in keys}
    check_access()
    request = httpx.Request('GET', ENDPOINT, params={
        'part': 'snippet,status', 'id': ','.join(keys),
        'fields': 'items(id,status/privacyStatus,snippet(title,description))',
    }, headers={'X-Goog-Api-Key': token, 'Accept-Encoding': 'identity'})
    # Use exactly one transport hop. No redirect handling, proxy env, client URL
    # logging, cookies, model credentials, or retries. Do not log exceptions.
    attempt = Call(ledger, 'youtube', 'videos.list', {'video_metadata'}, 'video_metadata')
    outcome = 'error'
    try:
        async with asyncio.timeout(4):
            async with httpx.AsyncHTTPTransport(trust_env=False, retries=0) as transport:
                payload = await _receive(transport, request)
        check_access()
        items = payload.get('items')
        if not isinstance(items, list) or 'error' in payload:
            raise ValueError('Missing video list')
        result = {}
        for key in keys:
            matches = [v for v in items if isinstance(v, dict) and v.get('id') == key]
            if len(matches) == 1 and _public(matches[0], key):
                result[key] = Source(matches[0], online=True)
            else:
                result[key] = Source(issue='mismatch')
        outcome = 'ok'
        return result
    except (TimeoutError, httpx.TimeoutException):
        return {k: Source(issue='timeout') for k in keys}
    except (httpx.HTTPError, OSError, ValueError, RecursionError):
        return {k: Source(issue='invalid') for k in keys}
    finally:
        check_access()
        attempt.save(outcome)
