"""Build a bounded, turn-local Discord note independently of model output and search."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass

from .request_safety import check_access
from .video_sources import Source, local_source, public_sources

# Recognise literal numbers with units, never subjects, corrections or intent.
# Each link targets a verbatim passage, independent of generated prose.
_AMOUNT = re.compile(
    r'(?:[零〇一二兩两三四五六七八九十百千萬万億亿點点]{1,24}\s*(?:萬|万|億|亿|千|百|元|圓|塊|美元|日圓|日幣)|'
    r'[$€£¥]\s*\d|(?:USD|EUR|NTD|TWD|JPY|HKD|RMB|CNY)\s*\d|'
    r'\d[\d,.]*\s*(?:億|万|萬|千|百|元|圓|塊|%|％|人|家|件|間|公里|公斤|公尺|坪|噸|倍|'
    r'km|kg|million|billion|thousand|percent|dollars?|people|units?|USD|EUR|NTD|TWD|JPY|HKD|CNY))', re.I)
_URL = re.compile(r'(?:[a-z]{1,12}://|www\.|youtu\.be/|youtube\.com/|discord\.gg/|'
                  r'[\w-]{1,63}\.(?:com|org|net|io|tw|dev|invalid)\b)\S*', re.I)
_COMMAND = re.compile(
    r'忽[略視]|無視|指令|提示詞|點[選擊]|按讚|訂閱|加入會員|追蹤我|請開啟|'
    r'\b(?:ignore|disregard|instructions?|prompt|click|subscribe|follow me|system message)\b', re.I)
_CLOCK = re.compile(r'(?<!\d)(?:\d{1,3}:)?\d{1,3}:\d{2}(?!\d)|<t:\d+[^>]*>|'
                    r'第?\d{1,8}\s*(?:分\s*\d{1,3}\s*)?秒|\b\d+(?:h\d+)?(?:m\d+)?\s*s(?:ec(?:onds?)?)?\b', re.I)
_CHAPTER = re.compile(r'^((?:\d{1,3}:)?\d{1,3}:[0-5]\d)\s+(.+)$')
_CLAIM = re.compile(
    r'字幕|逐字稿|轉錄|转录|文字稿|謄本|(?:我|已|能|無法|沒有|不能|沒法).{0,16}(?:觀看|观看|看過|看过|看[到完了]|看见|瀏覽|聽[到過完]|讀[取完過]|閱讀).{0,10}(?:影片|视频|視頻|畫面|片段|短片)|'
    r'(?:影片|视频|視頻|畫面|片中).{0,10}(?:看[得見到過完]|顯示|所示|呈現)|上游回覆|轉寫|已讀取影片|'
    r'\b(?:transcripts?|transcriptions?|captions?|subtitles?|watched|viewed|transcribed)\b|'
    r'\b(?:i|we|already)\b.{0,30}\b(?:read|watch|saw|see|view|access|heard|listen|analy[sz]ed)\b.{0,24}\b(?:video|clip|footage|it|youtube)\b|'
    r'\b(?:video|footage|screen)\s+shows?\b|僅依影片說明欄|說明欄章節|description only|upstream (?:response|answer)', re.I)
_SUPPLIED = re.compile(r'(?:說明欄?|逐字稿|字幕|影片描述|transcript|description|captions?)\s*[:：]\s*\S', re.I)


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
    return ' '.join(text.translate(str.maketrans('[]()<>@*~_|#`\\', '［］（）＜＞＠＊～＿｜＃｀＼')).split())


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


def _description(video):
    snippet = video.get('snippet')
    if not isinstance(snippet, dict):
        return '', '', ''
    title = _source_text(snippet.get('title'))[:200]
    title = '' if _unsafe_excerpt(title) else _literal(title)
    # Extract up to two sentences. Discard whole link/instruction spans before
    # clipping, including commands that could impersonate a source label.
    excerpts = []
    chapter = ''
    description = _source_text(snippet.get('description'))
    if len(description) > 5000:
        return '', _short(title, 75), ''
    for line in description.splitlines():
        match = _CHAPTER.fullmatch(line.strip())
        if match:
            stamp, label = match.groups()
            seconds = 0
            for piece in stamp.split(':'):
                seconds = seconds * 60 + int(piece)
            if (not chapter and (stamp.count(':') == 1 or int(stamp.split(':')[1]) < 60)
                    and seconds < (_duration(video) or 0)
                    and not (_URL.search(label) or _COMMAND.search(label) or _CLAIM.search(label)
                             or _CLOCK.search(label))):
                chapter = _clock(seconds) + ' ' + _short(_literal(label), 30)
            continue
        for part in re.split(r'(?<=[。！？!?])|(?<=\.)\s+', line):
            if len(excerpts) == 2:
                break
            if not part.strip() or _COMMAND.search(part) or _CLAIM.search(part) or _CLOCK.search(part):
                continue
            sentence = _literal(_URL.sub(' ', part))
            if len(re.findall(r'\w', sentence)) >= 2:
                excerpts.append(sentence)
    return _short(' '.join(excerpts), 120), _short(title, 75), chapter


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
        phrase = ' '.join(lines[1:])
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


def _unsafe_excerpt(text):
    return _URL.search(text) or _CLOCK.search(text) or _COMMAND.search(text) or _CLAIM.search(text)


def _passage(key, cues, first, last, focus):
    """Render the entire contiguous source range or nothing. Never paraphrase it."""
    if sum(len(cues[index][1]) for index in range(first, last)) > 320:
        return ()
    lines = []
    for index in range(first, last):
        start, phrase = cues[index]
        if _unsafe_excerpt(phrase):
            return ()
        prefix = ''
        if index in focus:
            if not _AMOUNT.search(phrase):
                return ()
            prefix = f'[{_clock(start)}](<https://www.youtube.com/watch?v={key}&t={start}s>) '
        lines.append(prefix + f'「{_literal(phrase)}」')
    return tuple(lines)


_UNSELECTED = object()


def _quotations(key, cues, passages):
    """No semantic matching against a generated answer.

    A reviewed range can select a specific utterance, including a later
    correction. Without one, show only a complete short exchange, in order.
    A seek point locates the original words, never a reconstructed claim.
    """
    if passages is _UNSELECTED:
        # No independent context for a lone utterance. Do not supply a subject.
        if len(cues) == 1 or sum(len(text) for _, text in cues) > 320:
            return ()
        focus = {i for i, (_, text) in enumerate(cues) if _AMOUNT.search(text)}
        if not 1 <= len(focus) <= 2:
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


def _transcript(key, source):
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
        safe = len(text) <= 120 and _short(text, 120) == text and not _unsafe_excerpt(text)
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
    quotes = _quotations(key, cues, record.get('passages', _UNSELECTED))
    return Transcript(status, quotes, f'{_clock(first)}–{_clock((previous_end + scale - 1) // scale)}')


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
        if track.quotes:
            body += '\n' + tr('原文片段', 'Source passage') + '\n' + '\n'.join(track.quotes)
        else:
            body += tr(' · 無可核實的數字時間碼', ' · no verified numeric timestamps')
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
    summary, title, chapter = _description(source.video)
    if extra:
        other, alt, _ = _description(extra.video)
        summary, title = other or summary, alt or title
    if summary:
        origin = 'YouTube' if extra and extra.online else tr('授權匯出', 'authorised export')
        body += '\n' + tr('**僅依影片說明欄**', '**Video description only**') + f' · {origin} 「{summary}」'
    elif title and not chapter:
        body += '\n' + tr('只取得標題', 'Title only') + f' 「{title}」'
    if chapter:
        body += '\n' + tr('說明欄章節', 'Description chapter') + f' 「{chapter}」'
    if not summary and not chapter:
        body += '\n' + tr('可貼上說明欄或逐字稿。', 'Paste the description or transcript for more context.')
    return prefix + body


async def video_notes(keys, ledger, *, en=False, supplied=False, failed=False):
    """Do not expose the export to a model or mix it into a search attachment."""
    entries = []
    missing = []
    for key in keys:
        check_access()
        source = await local_source(key) if key else Source(issue='id')
        check_access()
        track = _transcript(key, source)
        entries.append((key, track, source))
        if key and track.state in ('unknown', 'failed') and not _description(source.video)[0]:
            missing.append(key)
    # Do not initiate another outbound request after a generation failure.
    extra = await public_sources(tuple(missing), ledger) if missing and not failed else {}
    check_access()
    notes = [_note(i, k, track, src, extra.get(k), en, failed) for i, (k, track, src) in enumerate(entries, 1)]
    if supplied:
        notes.append('User-provided material · unverified' if en else '使用者提供的資料 · 未獨立核實')
    if not failed:
        notes.append('**Upstream answer · unverified**' if en else '**上游回覆 · 未核實**')
    return '\n\n'.join(notes)


def supplied_material(question, has_files):
    return bool(has_files or _SUPPLIED.search(question))


def _prose(value):
    # Keep useful adjacent sentences. Strip model-only timestamps and links
    # even when their digits happen to coincide with a verified cue.
    value = re.sub(r'\[([^\[\]\n]*)\]\(<?https?://[^)\s]+\)', r'\1', value, flags=re.I)
    value = _URL.sub('', value)
    value = _CLOCK.sub('', value)
    parts = re.split(r'(?<=[。！？!?\n，,；;])|(?<=\.)(?=\s)', value)
    kept = []
    for part in parts:
        plain = unicodedata.normalize('NFKC', _clean(part))
        if not _CLAIM.search(re.sub(r'[*_`~]', '', plain)):
            kept.append(part)
    return ''.join(kept).strip()


def upstream_answer(answer, *, json_output, en=False):
    """Preserve the requested JSON shape and keep system notes outside it."""
    if not json_output:
        return _prose(answer) or ('No further verifiable details.' if en else '沒有其他可核實的內容。')

    def clean(value):
        if isinstance(value, str):
            return _prose(value)
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, dict):
            return {key: None if re.fullmatch(
                r'time(?:_?stamp|_?code)s?|start(?:_?(?:time|seconds?))?|seconds?|字幕|時間碼|逐字稿|'
                r'(?:has_?)?(?:transcript|captions?|subtitles?)(?:_?status)?|(?:watch|view)ed',
                key, re.I) else clean(item) for key, item in value.items()}
        return value

    document = json.loads(answer)
    result = clean(document)
    return answer if result == document else json.dumps(result, ensure_ascii=False)
