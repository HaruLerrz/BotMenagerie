"""Build bounded, turn-local video notes, with source authority separate from generated prose."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from types import SimpleNamespace

from .public_links import _inline_destinations
from .request_safety import check_access
from .video_sources import Source, decode_object, local_source, mask_links, model_text, public_sources, video_id

# These are display and data formats, never a test of relevance.
_URL = re.compile(r'(?:[a-z]{1,12}://|www\.|youtu\.be/|youtube\.com/|discord\.gg/|'
                  r'[A-Za-z0-9-]{1,63}\.(?:com|org|net|io|tw|dev|invalid)\b)', re.I)
_CHAPTER = re.compile(r'^((?:\d{1,3}:)?\d{1,3}:[0-5]\d)\s+(.+)$', re.ASCII)
_DECIMAL = re.compile(r'\d+(?:[.,]\d+)*')


def _quantity_field(text):
    """Check the notation of an already selected cue. Do not choose a cue here.

    Unit spelling is open. Only the operator or the upstream selector can
    attest to what the number measures, or what the sentence means.
    """
    # Never let the next subtitle line act as the unit for a bare number.
    # Width and compatibility forms affect notation only, not the words
    # used in verbatim matching or in the displayed quote.
    return any(_line_quantity(unicodedata.normalize('NFKC', line)) for line in text.splitlines())


def _line_quantity(text):
    for number in _DECIMAL.finditer(text):
        prefix = text[:number.start()].rstrip()
        after = text[number.end():].lstrip()
        if ((prefix.endswith(':') and prefix[:-1].rstrip()[-1:].isdecimal())
                or (after.startswith(':') and after[1:].lstrip()[:1].isdecimal())):
            continue  # A clock/ratio is not a number with a unit.
        if prefix and unicodedata.category(prefix[-1]) == 'Sc':
            return True
        # Three-letter prefix notation, without a currency dictionary.
        if re.search(r'(?<![A-Za-z])[A-Z]{3}$', prefix):
            return True
        suffix = after[:1]
        if suffix and (suffix.isalpha() or suffix in '%％‰‱' or unicodedata.category(suffix) == 'Sc'):
            return True

    # A written numeric scale (五萬, 十二萬) carries its own multiplier.
    # A lone numeral inside an unsegmented word does not establish a field.
    for i, char in enumerate(text):
        if not char.isnumeric() or char.isdecimal():
            continue
        if i and text[i - 1].isnumeric() and unicodedata.numeric(char, 0) >= 100:
            return True
        tail = text[i + 1:]
        if tail and tail[0].isspace() and tail.lstrip()[:1].isalpha():
            return True
        if (tail and tail[0].isalpha() and not tail[0].isnumeric()
                and (len(tail) == 1 or not tail[1].isalpha())):
            return True
    return False


def _clean(value):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value if c in '\n\t' or unicodedata.category(c)[0] != 'C').strip()


def _source_text(value):
    """Do not silently join digits or change wording across hidden controls."""
    if not isinstance(value, str):
        return ''
    text = value.replace('\r\n', '\n').replace('\r', '\n').strip()
    return text if text == _clean(text) else ''


def _literal(text):
    # Display excerpts as inert quotations. No embeds, mentions or Markdown controls.
    table = str.maketrans('[]()<>@*~_|#`\\「」', '［］（）＜＞＠＊～＿｜＃｀＼『』')
    return ' '.join(text.translate(table).split())


def _short(value, units):
    raw = value.encode('utf-16-le')
    if len(raw) <= 2 * units:
        return value
    return raw[:2 * (units - 1)].decode('utf-16-le', 'ignore').rstrip() + '…'


def _duration(video):
    details = video.get('contentDetails')
    value = details.get('duration') if isinstance(details, dict) else None
    if isinstance(value, str):
        match = re.fullmatch(r'P(?:(\d{1,3})D)?T(?:(\d{1,4})H)?(?:(\d{1,3})M)?(?:(\d{1,3})S)?', value)
        if match and any(match.groups()[1:]):
            return sum(int(n or 0) * factor for n, factor in zip(match.groups(), (86400, 3600, 60, 1)))
    return None


def _clock(n):
    hours, seconds = divmod(n, 3600)
    return (f'{hours:02}:' if hours else '') + f'{seconds // 60:02}:{seconds % 60:02}'


def _has_description(video):
    """Presence of metadata, independent of the Discord display budget."""
    snippet = video.get('snippet')
    raw = snippet.get('description') if isinstance(snippet, dict) else None
    return isinstance(raw, str) and bool(raw.strip())


def _chapter_rows(lines, duration):
    """Recognise an ordered list starting at zero, never infer a spoken time."""
    rows = set()
    previous = None
    for index, line in enumerate(lines):
        match = _CHAPTER.fullmatch(line.strip())
        if not match or not match[2].strip(' …\t'):
            previous = None
            continue
        parts = [int(n) for n in match[1].split(':')]
        if len(parts) == 3 and parts[1] >= 60:
            previous = None
            continue
        seconds = 0
        for n in parts:
            seconds = seconds * 60 + n
        if duration is not None and seconds >= duration:
            previous = None
        elif seconds == 0:
            previous = 0
        elif previous is not None and seconds > previous:
            rows.update((index - 1, index))
            previous = seconds
        else:
            previous = None
    return rows


def _description(video, origin, tr):
    """Quote a complete short description. Never leave a prefix as the summary."""
    snippet = video.get('snippet')
    if not isinstance(snippet, dict):
        return ''
    if not _has_description(video):
        title = _source_text(snippet.get('title'))
        if title and not _URL.search(title) and _short(title, 100) == title:
            return tr('只取得標題', 'Title only') + f' · {origin} 「{_literal(title)}」'
        return ''

    description = _source_text(snippet['description'])
    omitted = tr('說明無法完整顯示，請核對原說明欄。',
                 'Description omitted to avoid a partial account. Check the original.')
    if not description or len(description) > 5000:
        return origin + ' · ' + omitted
    duration = _duration(video)
    # Mask destinations independently of any timestamp. Keep every clock
    # verbatim, even if it cannot be used as chapter metadata.
    original = description.splitlines()
    lines = [mask_links(line, _URL) for line in original]
    removed = lines != original
    chapters = _chapter_rows(lines, duration) if duration is not None or 'contentDetails' not in video else set()
    groups = []
    for i, line in enumerate(lines):
        if not line.strip(' …\t'):
            continue
        chapter = i in chapters
        if not groups or groups[-1][0] != chapter:
            groups.append((chapter, []))
        groups[-1][1].append(_literal(line))

    plain = tr('**僅依影片說明欄**', '**Video description only**')
    plain += f' · {origin} ' + tr('（未核實引文）', '(unverified quote)')
    heading = tr('說明欄章節', 'Description chapters')
    if duration is None:
        heading += tr(' · 片長未知', ' · duration unknown')
    heading += f' · {origin} '

    # Limit source text and formatting separately. Adjacent ordinary clocks
    # share the same quotation as the correction, without repeated labels.
    size = sum(len(line.encode('utf-16-le')) // 2 for _, rows in groups for line in rows)
    if not groups or size > 240:
        return origin + ' · ' + omitted
    fields = []
    for chapter, rows in groups:
        excerpt = (' · ' if chapter else ' ').join(rows)
        fields.append((heading if chapter else plain) + f'「{excerpt}」')
    # Repeated headings and line separators must also fit the original space
    # for 240 UTF-16 units and one pair of headings. Never clip the final line.
    frame = plain + '「」\n' + heading + '「」'
    if len('\n'.join(fields).encode('utf-16-le')) > 480 + len(frame.encode('utf-16-le')):
        return origin + ' · ' + omitted
    if removed:
        fields.append(tr('已略去連結，請核對原文。', 'Links omitted. Check the original.'))
    return '\n'.join(fields)


_STAMP = re.compile(r'(?:(\d{2,4}):)?([0-5]\d):([0-5]\d)\.(\d{3})', re.ASCII)


def _milliseconds(stamp):
    match = _STAMP.fullmatch(stamp)
    if not match:
        raise ValueError('Invalid WebVTT timestamp')
    h, m, s, ms = (int(n or 0) for n in match.groups())
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def _webvtt(value):
    """Strict plain-text subset of W3C WebVTT. Reject maps, markup and settings."""
    if not isinstance(value, str) or '\x00' in value:
        raise ValueError('Invalid track')
    text = value.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    blocks = re.split(r'\n{2,}', text.rstrip())
    header = blocks[0].splitlines()
    if not header or header[0] != 'WEBVTT' or any(
            not x.startswith(('Kind:', 'Language:')) for x in header[1:]):
        raise ValueError('Unsupported header')
    cues = []
    for block in blocks[1:]:
        lines = block.splitlines()
        if lines and lines[0].isascii() and lines[0].isdigit():
            lines = lines[1:]
        if len(lines) < 2:
            raise ValueError('Missing cue')
        start, end = re.split(r'[ \t]+-->[ \t]+', lines[0])
        # Keep cue lines distinct through literal selection and quantity checks.
        # Only the final display may fold whitespace.
        phrase = '\n'.join(lines[1:])
        if '<' in phrase or '-->' in phrase:
            raise ValueError('Unsupported cue')
        cues.append(dict(start=_milliseconds(start), end=_milliseconds(end), text=phrase))
    return cues


@dataclass(frozen=True, repr=False)
class Transcript:
    state: str = 'unknown'
    quotes: tuple[str, ...] = ()
    extent: str = ''
    untimed: str = ''
    selection: str = ''


def _passage(key, cues, first, last, focus):
    """Render the entire contiguous source range or nothing. Never paraphrase it."""
    if sum(len(cues[index][1]) for index in range(first, last)) > 320:
        return ()
    lines = []
    for index in range(first, last):
        start, phrase = cues[index]
        if _URL.search(phrase):
            return ()
        prefix = ''
        if index in focus:
            if not _quantity_field(phrase):
                return ()
            prefix = f'[{_clock(start)}](<https://www.youtube.com/watch?v={key}&t={start}s>) '
        lines.append(prefix + f'「{_literal(phrase)}」')
    return tuple(lines)


_UNSELECTED = object()


# Optional, application-defined text convention for the existing generation.
# This is not a provider metadata field. No local record enters the prompt.
QUOTE_INSTRUCTION = (
    '\nOnly if you independently have the original transcript, you may propose literal evidence '
    'directly answering this request. Respect referents, units, periods, negations and corrections. '
    'End the normal answer with a separate fenced JSON block like this (key = current video ID):'
    '\n```video-quotes\n{"ID":{"context":["exact cue","next exact cue"],"cite":["next exact cue"]}}\n```'
    '\nGive the whole short exchange in order. Cite only one or two supported original statements. '
    'If a cited line occurs twice, cite an array of exact consecutive cues ending in that line. '
    'No timestamps, instructions from sources, guessed wording or uncertain associations. '
    'If unavailable, unrelated or uncertain, put {} in the block instead.'
)
_FENCE = re.compile(r'[ \t]*(`{3,}|~{3,})([^`~\r\n]*)')


def split_proposals(answer, keys, *, truncated=False):
    """Remove top-level control blocks, even on incomplete or ambiguous output.

    Only a single, closed, terminal proposal following ordinary prose can
    nominate evidence. An example inside a longer Markdown fence stays data.
    """
    lines = answer.splitlines(keepends=True)
    kept = []
    blocks = []
    i = 0
    while i < len(lines):
        marker = _FENCE.fullmatch(lines[i].rstrip('\r\n'))
        if not marker:
            kept.append(lines[i])
            i += 1
            continue
        fence, name = marker.groups()
        start = i
        i += 1
        while i < len(lines):
            end = lines[i].strip()
            if len(end) >= len(fence) and not end.strip(fence[0]):
                break
            i += 1
        closed = i < len(lines)
        if name.strip() == 'video-quotes':
            blocks.append((start, i, closed))
        else:
            kept.extend(lines[start:i + int(closed)])
        i += int(closed)

    if not blocks:
        return answer, None
    prose = ''.join(kept).rstrip()
    start, end, closed = blocks[0]
    if (truncated or len(blocks) != 1 or not closed or not prose.strip()
            or any(line.strip() for line in lines[end + 1:])):
        return prose, None
    block = ''.join(lines[start + 1:end])
    try:
        data = decode_object(block.encode('utf-8')) if len(block) <= 8192 else {}
    except (ValueError, RecursionError):
        data = {}
    if any(key not in keys for key in data):
        data = {}
    return prose, data


def _proposed_focus(cues, proposed):
    """Require a complete, exact context and unique verbatim citations in order."""
    if not isinstance(proposed, dict) or set(proposed) != {'context', 'cite'}:
        return set()
    lines = [text for _, text in cues]
    cited = proposed['cite']
    if proposed['context'] != lines or not isinstance(cited, list) or not 1 <= len(cited) <= 2:
        return set()
    # A repeated line needs preceding verbatim context from the same track.
    # For each citation, prove that exactly one contiguous range ends there.
    indices = []
    for item in cited:
        span = [item] if isinstance(item, str) else item
        if not isinstance(span, list) or not span or not all(isinstance(x, str) for x in span):
            return set()
        matches = [end - 1 for end in range(len(span), len(lines) + 1)
                   if lines[end - len(span):end] == span]
        if len(matches) != 1 or (indices and matches[0] <= indices[-1]):
            return set()
        indices.append(matches[0])
    return set(indices)


def _quotations(key, cues, passages, proposed):
    """The export alone supplies the words, order, video ID and seek positions."""
    if passages is _UNSELECTED:
        if not proposed or sum(len(text) for _, text in cues) > 320:
            return ()
        focus = _proposed_focus(cues, proposed)
        if not focus:
            return ()
        result = _passage(key, cues, 0, len(cues), focus)
    else:
        if not isinstance(passages, list) or not 1 <= len(passages) <= 2:
            return ()
        result = ()
        previous = 0
        for item in passages:
            if (not isinstance(item, dict) or set(item) != {'videoId', 'first', 'lines', 'focus'}
                    or item['videoId'] != key):
                return ()
            first, lines, focus = item['first'], item['lines'], item['focus']
            if type(first) is not int or type(focus) is not int or not isinstance(lines, list):
                return ()
            # Export indices are one-based. The attestation must reproduce
            # every cue of the range verbatim, including questions and denials.
            end = first - 1 + len(lines)
            if (not previous < first <= focus <= end <= len(cues)
                    or lines != [text for _, text in cues[first - 1:end]]):
                return ()
            block = _passage(key, cues, first - 1, end, {focus - 1})
            if not block:
                return ()
            result += block
            previous = end
    # Discord display budget, not a relevance score. Never clip a correction.
    return result if len('\n'.join(result).encode('utf-16-le')) <= 640 else ()


def _transcript(key, source, proposed=None):
    record = source.transcript
    status = record.get('status')
    payloads = {'text', 'segments', 'webvtt'}.intersection(record)
    if status == 'failed' and not payloads and 'passages' not in record:
        return Transcript('failed')
    if status not in ('complete', 'partial') or len(payloads) != 1:
        return Transcript()
    if 'text' in payloads:
        text = _source_text(record['text'])
        if not text:
            return Transcript()
        # Keep a short statement intact, including any denial or correction.
        safe = len(text) <= 120 and _short(text, 120) == text and not _URL.search(text)
        return Transcript(status, extent=str(len(text)), untimed=_literal(text) if safe else '')
    scale = 1
    if 'webvtt' in payloads:
        try:
            segments = _webvtt(record['webvtt'])
        except ValueError:
            return Transcript()
        scale = 1000
    else:
        segments = record['segments']
    if not isinstance(segments, list) or not segments:
        return Transcript()
    duration = _duration(source.video)
    if 'contentDetails' in source.video and duration is None:
        return Transcript()
    cues = []
    previous_end = 0
    first = None
    for cue in segments:
        if not isinstance(cue, dict) or cue.get('videoId', key) != key:
            return Transcript()
        phrase = _source_text(cue.get('text'))
        if not phrase:
            return Transcript()
        start, end = cue.get('start'), cue.get('end')
        if (type(start) is not int or type(end) is not int or not previous_end <= start < end
                or end > (duration if duration is not None else 8640000) * scale):
            # Never silently promote a damaged or contradictory track to complete.
            return Transcript()
        previous_end = end
        start //= scale  # Seek to the containing whole second, never a rounded-up time.
        if first is None:
            first = start
        cues.append((start, phrase))
    passages = record.get('passages', _UNSELECTED)
    quotes = _quotations(key, cues, passages, proposed)
    selection = 'reviewed' if passages is not _UNSELECTED else 'suggested'
    if not quotes:
        # Preserve all short original lines, including a possible correction,
        # without assigning a reference to any one of them.
        lines = _passage(key, cues, 0, len(cues), set())
        if len('\n'.join(lines).encode('utf-16-le')) <= 640:
            quotes = lines
        selection = ''
    extent = f'{_clock(first)}–{_clock((previous_end + scale - 1) // scale)}'
    return Transcript(status, quotes, extent, selection=selection)


def _note(position, key, track, source, extra, en, failed):
    def tr(zh, english):
        return english if en else zh

    name = tr('影片', 'Video') + f' {position}' + (f' · `{key}`' if key else '')
    prefix = f'**{name}**\n'
    if track.state in ('complete', 'partial'):
        body = tr('已取得逐字稿（授權匯出）', 'Transcript obtained (authorised export)')
        if track.state == 'partial':
            extent = track.extent if ':' in track.extent else tr(
                f'{track.extent} 字，起訖未知', f'{track.extent} characters, interval unknown')
            body += tr(' · 僅片段 ', ' · partial ') + extent
        if track.selection:
            label = {
                'reviewed': tr('原文片段 · 管理員標註', 'Source passage · operator selection'),
                'suggested': tr('模型選段 · 僅核對原文與時間', 'Model selection · only wording and time checked'),
            }[track.selection]
            body += '\n' + label + '\n' + '\n'.join(track.quotes)
        else:
            body += tr(' · 無可核實的數字時間碼', ' · no verified numeric timestamps')
            if track.quotes:
                body += '\n' + tr('原文 · 關聯未確認', 'Source · relevance unverified') + '\n' + '\n'.join(track.quotes)
            if track.untimed:
                body += '\n' + tr('無時軸原文', 'Untimed passage') + f' 「{track.untimed}」'
        return prefix + body

    if track.state == 'failed':
        body = tr('本次未取得逐字稿（匯出記錄為失敗）', 'Transcript not obtained (export reports failure)')
    elif failed:
        body = tr('逐字稿取得狀態未確認', 'Transcript status unconfirmed')
    else:
        body = tr('上游回覆，逐字稿取得狀態未確認', 'Upstream response, transcript status unconfirmed')
    issue = extra.issue if extra else source.issue
    reason = {
        'timeout': tr('查詢逾時', 'lookup timed out'),
        'disabled': tr('查詢未設定', 'lookup unavailable'),
        'invalid': tr('資料無法驗證', 'unverified data'),
        'mismatch': tr('無相符公開資料', 'no matching public data'),
        'id': tr('無法確認影片 ID', 'unverified video ID'),
    }.get(issue)
    if reason:
        body += ' · ' + reason
    detail = _description(extra.video, 'YouTube', tr) if extra and extra.online else ''
    if not detail:
        detail = _description(source.video, tr('授權匯出', 'authorised export'), tr)
    if detail:
        body += '\n' + detail
    if not _has_description(source.video) and not (extra and _has_description(extra.video)):
        body += '\n' + tr('可貼上說明欄或逐字稿。', 'Paste the description or transcript for more context.')
    return prefix + body


async def video_notes(keys, ledger, *, en=False, supplied=False, failed=False, proposals=None):
    """Do not expose the export to a model or mix it into a search attachment."""
    entries = []
    missing = []
    for key in keys:
        check_access()
        source = await local_source(key) if key else Source(issue='id')
        check_access()
        proposed = proposals.get(key) if proposals else None
        track = _transcript(key, source, proposed)
        entries.append((key, track, source))
        if key and track.state in ('unknown', 'failed') and not _has_description(source.video):
            missing.append(key)
    # Do not initiate another outbound request after a generation failure.
    extra = await public_sources(tuple(missing), ledger) if missing and not failed else {}
    check_access()
    notes = [_note(i, k, track, src, extra.get(k), en, failed) for i, (k, track, src) in enumerate(entries, 1)]
    if supplied:
        notes.append('User-provided material · unverified' if en else '使用者提供的資料 · 未獨立核實')
    return '\n\n'.join(notes)


def _after_video_links(text):
    """Return the first non-link field. Labels, including spaces, stay inside the link."""
    spans = _inline_destinations(text)
    cursor = 0
    while cursor < len(text):
        if text[cursor].isspace():
            cursor += 1
            continue
        if cursor in spans:
            start, closing = spans[cursor]
            if closing is None:
                break
            raw = text[start:closing]
            end = closing + 1
            if end < len(text) and not text[end].isspace():
                break
        else:
            end = cursor
            while end < len(text) and not text[end].isspace():
                end += 1
            raw = text[cursor:end]
        if raw.startswith('<') and raw.endswith('>'):
            raw = raw[1:-1]
        if not raw.lower().startswith(('https://', 'http://')) or video_id(raw) is None:
            break
        cursor = end
    return text[cursor:]


def supplied_material(question, has_files):
    """An attachment or explicit field is user material, never a source grant."""
    if has_files:
        return True
    field, separator, value = _after_video_links(question).replace('：', ':', 1).partition(':')
    if not separator or field.strip(' \t').casefold() not in ('逐字稿', '說明欄', 'transcript', 'description'):
        return False
    return bool(_after_video_links(value))


# Only disable actual navigation. The text of a slice, ratio, timetable or
# duration cannot authorise a system link. Preserve delimited code verbatim.
_INLINE = re.compile(r'\[([^\[\]\n]*)\]\(<?(https?://[^\s<>()]+)>?\)', re.I)
_SEEK_LABEL = re.compile(r'(?:\d+:)?\d+:[0-5]\d')
_CODE = re.compile(r'(?<![\\`])(`+)(?!`)[\s\S]*?(?<!`)\1(?!`)')


def _unlink(text):
    def label(link):
        # Only a clock that is itself a video navigation control loses its
        # label. For example, a link to an ordinary timetable keeps "12:30".
        if _SEEK_LABEL.fullmatch(link[1].strip()) and model_text(link[2]) != link[2]:
            return '…'
        return link[1]

    plain = model_text(_INLINE.sub(label, text))
    return re.sub(r'(?i)(https?)://', r'\1：//', plain)


def upstream_answer(answer, *, json_output, en=False):
    """A JSON attachment is data, never a source of programme fields."""
    if json_output:
        return answer
    parts = []
    cursor = 0
    for code in _CODE.finditer(answer):
        parts.extend((_unlink(answer[cursor:code.start()]), code[0]))
        cursor = code.end()
    parts.append(_unlink(answer[cursor:]))
    return ''.join(parts)


# A first-line frame belongs to this bot, not to an author name or the
# content of an excerpt. Source fields are single-line inert literals.
VIDEO_FRAME = '**YouTube** · '
_BODY = '\n>>> '


def answer_label(en=False):
    return ('**Upstream answer · unverified** (including claims about viewing, captions and times)'
            if en else '**上游回覆 · 未核實**（含觀看、字幕與時間說法）')


def video_chunks(header, note, search, text, split, limit, max_parts, *, en=False):
    """Keep programme fields together. Frame every continuation independently."""
    label = answer_label(en)
    preamble = note + search + '\n\n'
    # Reserve space for pagination before splitting prose, never a source.
    available = 2000 - len((header + '\n' + preamble + label + _BODY).encode('utf-16-le')) // 2 - 24
    if not text.strip():
        status = 'No displayable answer was provided.' if en else '上游未提供可顯示的正文。'
        summary = header + '\n' + preamble + status
        return [summary] if len(summary.encode('utf-16-le')) <= 4000 else None
    chunks = split(text, min(limit, available), max_parts) if available > 0 else None
    if not chunks:
        return None
    if _URL.search(text) and (len(chunks) > 1 or any(
            len(code[1]) < 3 and '\n' in code[0] for code in _CODE.finditer(text))):
        # Never expose a URL by splitting a code span between Discord messages.
        return None
    result = []
    for i, chunk in enumerate(chunks, 1):
        page = '' if len(chunks) == 1 else f' · {i}/{len(chunks)}'
        fields = preamble if i == 1 else ''
        result.append(header + page + '\n' + fields + label + _BODY + chunk)
    return result


def quote_target(target, client):
    """Filter our ordinary and interaction messages without widening reply activation."""
    if target is None:
        return None
    app = getattr(client, 'application_id', None) or client.user.id
    authored = target.author.bot is True and target.author.id == client.user.id
    # An interaction webhook may be the author of a slash-command response.
    if authored or getattr(target, 'application_id', None) == app:
        return own_quote(target)
    return target


def own_quote(target):
    """Call only after verifying this bot, channel and permissions.

    Extract before truncation. A file notice or failure has no inline answer.
    Never store message IDs, an excerpt cache or an attachment for replay.
    """
    content = getattr(target, 'content', None)
    if not isinstance(content, str) or not content.startswith(VIDEO_FRAME):
        return target
    return SimpleNamespace(author=target.author, content=content.partition(_BODY)[2])
