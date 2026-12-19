"""Bounded static text extraction. No I/O, script execution or schema lookups."""
from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
import re
from urllib.parse import urljoin, urlsplit

MAX_EXTRACTED_CHARS = 1800
_MIN_BODY = 80
_SAMPLE = MAX_EXTRACTED_CHARS + 1  # One character of lookahead for exact clipping.
_ARTICLE_TYPES = {'Article', 'NewsArticle', 'BlogPosting'}
_SCHEMA = re.compile(r'^(?:https?://schema\.org/|schema:)')
_MARKUP = re.compile(r'<[!/?a-zA-Z]|[\x00\ud800-\udfff]')
_OMIT = {'script', 'style', 'noscript', 'svg', 'canvas', 'iframe', 'object', 'template',
         'form', 'nav', 'footer', 'aside', 'header', 'dialog', 'menu'}
_VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
_HIDDEN = re.compile(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)', re.I)
_LOGIN = re.compile(r'^(?:log\s*in|sign\s*in|登入|登錄)(?:$| [|\-–—:]| to )|'
                    r'(?:please|must|need to) (?:log|sign)\s*in\b|請先登入|需要登入', re.I)
_REQUIRES_JS = re.compile(r'(?:enable|requires?) javascript|javascript (?:is )?(?:required|disabled)|'
                          r'(?:啟用|開啟) javascript', re.I)
# Class/id words are not independent HTML regions. Accept a complete component
# name or a small set of component affixes, never arbitrary infixes.
_COMPONENTS = frozenset(
    'nav navigation menu sidebar footer related recommend recommended recommendation recommendations '
    'social share sharing ad ads advert adverts advertisement advertisements advertising sponsored '
    'breadcrumb breadcrumbs comment comments'.split())
_PREFIXES = frozenset(
    'page site global main header primary secondary mobile sticky top bottom left right '
    'entry post article inline block widget'.split())
_PARTS = frozenset(
    'area bar list menu nav navigation item items panel card cards grid slot slots rail widget '
    'wrap wrapper container box banner section unit links link buttons icons tools share '
    'posts post articles article stories news content recommendations products left right top bottom '
    'primary secondary'.split())
_BODY_FIELDS = {'article-body', 'article-content', 'entry-body', 'entry-content',
                'post-content', 'post-body', 'story-body', 'story-content', 'main-content'}
_ACCESS_LABELS = {'pay-wall', 'login-required', 'requires-login', 'members-only',
                  'subscription-required', 'subscribers-only'}
_WIDGET_ROLES = {'navigation', 'complementary', 'contentinfo', 'banner', 'menu', 'menubar'}
_PAYWALL = re.compile(r'(?:subscribe|sign up|log in|sign in) to (?:continue|read|unlock)|'
                      r'(?:subscribers?|members?) only|(?:訂閱|登入)(?:後|以|才能|才可)(?:繼續|閱讀|查看)|'
                      r'(?:會員|訂戶)限定', re.I)


def _is_component(token: str, primary: bool) -> bool:
    if token in ('more-stories', 'also-read', 'read-next'):
        return True
    # A sidebar position can describe the layout of the primary region.
    if primary and token in ('sidebar-left', 'sidebar-right'):
        return False
    parts = token.split('-', 4)
    if len(parts) > 1 and parts[0] in _PREFIXES:
        parts = parts[1:]
    return (len(parts) <= 3 and parts[0] in _COMPONENTS
            and all(part in _PARTS or part.isdecimal() for part in parts[1:]))


@dataclass(frozen=True)
class Extract:
    status: str
    text: str = field(default='', repr=False)
    source: str = ''
    truncated: bool = False


def _sample(value: str, limit: int = _SAMPLE) -> str:
    """Collapse whitespace without materializing a page-sized list of words."""
    words = []
    used = 0
    for token in re.finditer(r'\S+', value):
        if words:
            used += 1
        part = value[token.start():min(token.end(), token.start() + limit - used)]
        words.append(part)
        used += len(part)
        if used == limit:
            break
    return ' '.join(words)


def _without_duplicates(pairs):
    node = dict(pairs)
    if len(pairs) != len(node):
        raise ValueError('Ambiguous object')
    return node


def _same_page(url: str, ref: object) -> bool:
    """Compare identifiers locally. A fragment may name a node on this page."""
    if isinstance(ref, dict):
        ids = [ref[k] for k in ('@id', 'url') if k in ref]
        return bool(ids) and all(isinstance(i, str) and _same_page(url, i) for i in ids)
    if not isinstance(ref, str) or not ref or len(ref) > 2048 or re.search(r'[\s\\\x00-\x1f]', ref):
        return False
    try:
        here, other = urlsplit(url), urlsplit(urljoin(url, ref))
        return (other.scheme == 'https' and other.username is None and other.port in (None, 443)
                and other.hostname == here.hostname and (other.path or '/') == (here.path or '/')
                and other.query == here.query)
    except ValueError:
        return False


class _Articles:
    """Inspect only top-level entries and @graph. Never visit recommendation objects."""
    def __init__(self, url):
        self.url = url
        self.blocks = 0
        self.remaining = 256 * 1024
        self.tokens = 4096
        self.denied = False
        self.entries = 0
        self.matches = 0
        self.bound = False
        self.body = ''
        self.metadata = False

    def _budget(self, raw):
        # Count containers and separators before allocating JSON objects. With
        # valid JSON these also bound scalar values, including keys and arrays.
        depth = 0
        quoted = escaped = False
        for c in raw:
            if quoted:
                if escaped:
                    escaped = False
                elif c == '\\':
                    escaped = True
                elif c == '"':
                    quoted = False
            elif c == '"':
                quoted = True
            elif c in '{}[],:':
                self.tokens -= 1
                if c in '[{':
                    depth += 1
                elif c in ']}':
                    depth -= 1
                if self.tokens < 0 or not 0 <= depth <= 20:
                    return False
        return depth == 0 and not quoted

    def add(self, raw):
        self.blocks += 1
        if self.blocks > 12 or len(raw) > 128 * 1024 or len(raw) > self.remaining or self.tokens <= 0:
            return
        self.remaining -= len(raw)
        if not self._budget(raw):
            return
        try:
            data = json.loads(raw, object_pairs_hook=_without_duplicates, parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            return
        self._visit(data)

    def _visit(self, node):
        if isinstance(node, list):
            for item in node:
                self._visit(item)
        elif isinstance(node, dict):
            if '@graph' in node:
                self._visit(node['@graph'])
            kinds = node.get('@type')
            if not isinstance(kinds, list):
                kinds = [kinds]
            types = {_SCHEMA.sub('', k) for k in kinds if isinstance(k, str)}
            is_article = not types.isdisjoint(_ARTICLE_TYPES)
            if is_article:
                self.metadata = True
                self.entries += 1
            elif 'WebPage' not in types:
                return
            refs = [node[k] for k in ('url', '@id', 'mainEntityOfPage') if k in node]
            if any(not _same_page(self.url, ref) for ref in refs):
                return
            if _restricted(node):
                self.denied = True
                return
            if not is_article:
                return
            body = node.get('articleBody')
            if not isinstance(body, str) or _MARKUP.search(body) or body.lstrip().startswith(('{', '[')):
                return
            value = _sample(body)
            if len(value) < 300:
                return  # Short structured summaries need visible corroboration.
            if refs and not self.bound:
                self.bound = True
                self.matches = 0
            if self.bound == bool(refs):
                self.matches += 1
                self.body = value

    def selected(self):
        # Without identifiers, even a single usable body in a collection may
        # belong to a different story. Prefer visible text in that case.
        return self.body if self.matches == 1 and (self.bound or self.entries == 1) else ''


def _reject_constant(_):
    raise ValueError('Invalid JSON constant')


def _restricted(node):
    if isinstance(node, list):
        return any(_restricted(item) for item in node)
    if not isinstance(node, dict):
        return False
    free = node.get('isAccessibleForFree', True)
    return (free is not True and free != 'true') or _restricted(node.get('hasPart'))


class _Buffer:
    """Store at most a clipped prefix, even for highly fragmented input."""
    def __init__(self, limit=_SAMPLE):
        self.limit = limit
        self.value = ''

    def append(self, data):
        if len(self.value) >= self.limit:
            return
        part = _sample(data, self.limit - len(self.value))
        if part:
            self.value = (self.value + (' ' if self.value else '') + part)[:self.limit]


class _Section:
    """Keep direct text and a fallback for one short nested fragment, both bounded."""
    def __init__(self, depth):
        self.depth = depth
        self.direct = _Buffer()
        self.combined = _Buffer(2 * _MIN_BODY)  # Both fragments must be below the minimum.
        self.children = 0

    def append(self, data):
        self.direct.append(data)
        self.combined.append(data)

    def include(self, excerpt):
        if excerpt:
            self.children += 1
            if self.children == 1 and len(excerpt) < _MIN_BODY:
                self.combined.append(excerpt)

    def excerpt(self):
        if self.children == 1 and len(self.direct.value) < _MIN_BODY:
            return self.combined.value
        return self.direct.value


class _Document(HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.articles = _Articles(url)
        self.title = _Buffer(161)
        self.visible = _Buffer()
        self.page = _Section(0)
        self.best = {'article': '', 'html': '', 'main': ''}
        self.script_gate = self.hidden_primary = False
        self.sections = {}
        self.stack = []
        self.omitted = None
        self.in_title = None
        self.structured = False
        self.denied = self.needs_js = self.metadata = False

    def _current(self):
        return next(reversed(self.sections.values()), self.page)

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 128 or len(attrs) > 120:
            raise ValueError('Excessive markup')
        info = {k: v or '' for k, v in attrs}
        if tag == 'input' and info.get('type', '').strip().lower() == 'password':
            self.denied = True
        if ('isaccessibleforfree' in info.get('itemprop', '').lower().split()
                and info.get('content', '').strip().lower() in ('0', 'false')):
            self.denied = True
        if tag == 'meta':
            key = (info.get('name') or info.get('property', '')).lower()
            if key in ('description', 'og:description') and info.get('content', '').strip():
                self.metadata = True
        if tag in _VOID:
            return
        self.stack.append(tag)
        if self.omitted is not None:
            return
        level = len(self.stack)
        roles = info.get('role', '').lower().split()
        labels = (info.get('class', '') + ' ' + info.get('id', '')).lower()
        names = set(re.sub('[-_]+', '-', labels).split())
        marked = bool(names & _BODY_FIELDS) or 'articlebody' in info.get('itemprop', '').lower().split()
        root = tag in ('html', 'body')
        primary = root or tag in ('article', 'main') or 'main' in roles or marked
        if 'paywall' in labels or names & _ACCESS_LABELS or (primary and names & {'login', 'sign-in'}):
            self.denied = True
        if ('hidden' in info or info.get('aria-hidden', '').strip().lower() == 'true'
                or _HIDDEN.search(info.get('style', ''))):
            # A schema excerpt elsewhere in the page cannot establish visibility.
            if primary:
                self.hidden_primary = True
            self.omitted = level
        elif (not _WIDGET_ROLES.isdisjoint(roles)
              or (not root and any(_is_component(name, primary) for name in names))):
            self.omitted = level
        elif tag in _OMIT:
            self.omitted = level
            self.structured = (tag == 'script' and 'src' not in info
                               and info.get('type', '').split(';')[0].strip().lower() == 'application/ld+json')
        elif tag == 'title':
            self.in_title = level
        elif primary and not root:
            key = 'article' if tag == 'article' else 'main' if tag == 'main' or 'main' in roles else 'html'
            if key not in self.sections:
                self.sections[key] = _Section(level)

    def handle_endtag(self, tag):
        if tag not in self.stack:
            return
        while self.stack:
            level = len(self.stack)
            closed = self.stack.pop()
            if self.omitted == level:
                self.omitted = None
                self.structured = False
            if self.in_title == level:
                self.in_title = None
            if self._current().depth == level:
                key, section = self.sections.popitem()
                text = section.excerpt()
                # A different selection must not mask a restriction on a shorter section.
                if _LOGIN.search(text[:240]) or _PAYWALL.search(text):
                    self.denied = True
                if _REQUIRES_JS.search(text[:240]):
                    self.script_gate = True
                if len(text) > len(self.best[key]):
                    self.best[key] = text
                self._current().include(text)
            if closed == tag:
                break

    def handle_data(self, data):
        if self.structured:
            self.articles.add(data)
        elif self.omitted is not None:
            if self.stack[self.omitted - 1] == 'noscript' and _REQUIRES_JS.search(data[:240]):
                self.needs_js = True
        elif self.in_title is not None:
            self.title.append(data)
        else:
            self.visible.append(data)
            # Keep a bounded prefix per region. Do not join distinct article
            # cards into a synthetic body or let a long preamble use this budget.
            self._current().append(data)
            if _PAYWALL.search(data):
                self.denied = True

    def _visible_candidate(self):
        # Prefer a semantic article, then an explicit body field, then main.
        # A short teaser may otherwise hide a much longer section.
        valid = [(name, text) for name, text in self.best.items() if len(text) >= _MIN_BODY]
        if not valid:
            return 'html', self.page.excerpt()
        first = len(valid[0][1])
        if first < 300:
            for candidate in valid[1:]:
                if len(candidate[1]) >= max(300, first * 2):
                    return candidate
        return valid[0]

    def result(self):
        while self.stack:
            self.handle_endtag(self.stack[-1])
        title, visible, articles = self.title.value, self.visible.value, self.articles
        if (self.denied or articles.denied or _LOGIN.search(title) or _PAYWALL.search(title)
                or _LOGIN.search(visible[:240]) or _PAYWALL.search(visible)):
            return Extract('access_denied')
        if (self.script_gate or _REQUIRES_JS.search(visible[:240])
                or (self.needs_js and len(visible) < _MIN_BODY)):
            return Extract('requires_js')
        structured = '' if self.hidden_primary else articles.selected()
        choices = (('json-ld', structured), self._visible_candidate())
        for source, body in choices:
            if len(body) >= _MIN_BODY:
                if _LOGIN.search(body[:240]) or _PAYWALL.search(body):
                    return Extract('access_denied')
                if _REQUIRES_JS.search(body[:240]):
                    return Extract('requires_js')
                value = ('Page title: ' + title[:160] + '\n' if title else '') + body
                return Extract('html', value[:MAX_EXTRACTED_CHARS], source,
                               len(value) > MAX_EXTRACTED_CHARS or len(title) > 160)
        return Extract('metadata_only' if title or visible or self.metadata or articles.metadata else 'empty')


def extract(raw: bytes | bytearray, kind: str, url: str) -> Extract:
    """Extract an excerpt only. The caller checks MIME and limits bytes before decoding."""
    if b'\x00' in raw or raw.startswith((b'%PDF-', b'PK\x03\x04', b'\x89PNG', b'\xff\xd8\xff')):
        return Extract('unsupported_content')
    text = raw.decode('utf-8-sig', 'replace')
    if re.match(r'\s*(?:\{\s*"|\[\s*\{)', text):
        return Extract('unsupported_content')
    if kind == 'text/plain':
        if re.match(r'\s*(?:<!doctype\s+html|<[a-z][\w:-]*(?:\s[^<>]*)?/?>)', text, re.I):
            return Extract('unsupported_content')
        value = _sample(text)
        if not value:
            return Extract('empty')
        return Extract('text', value[:MAX_EXTRACTED_CHARS], 'plain', len(value) > MAX_EXTRACTED_CHARS)
    if text.count('<') > 16000 or text.count('&') > 32000:
        return Extract('invalid_response')
    page = _Document(url)
    try:
        page.feed(text)
        page.close()
    except (AssertionError, ValueError):
        return Extract('invalid_response')
    return page.result()
