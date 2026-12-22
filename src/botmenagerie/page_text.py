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
# Class/id words are not independent HTML regions. Accept a complete component
# name or a small set of component affixes, never arbitrary infixes.
_COMPONENTS = frozenset(
    'nav navigation menu sidebar footer related recommend recommended recommendation recommendations '
    'social share sharing ad ads advert adverts advertisement advertisements advertising sponsored '
    'breadcrumb breadcrumbs comment comments'.split())
_PREFIXES = frozenset(
    'page site global main header primary secondary mobile sticky top bottom left right '
    'entry post article inline block widget widgets wp recent latest popular'.split())
_PARTS = frozenset(
    'area areas bar list menu nav navigation item items panel panels card cards grid slot slots rail '
    'widget widgets wrap wrapper wrappers container containers box boxes banner banners section sections '
    'unit links link buttons icons tools share '
    'posts post articles article stories news content recommendations products left right top bottom '
    'primary secondary inner outer body holder holders module modules column columns thread threads feed feeds '
    'group groups slider sliders carousel carousels'.split())
_CARDS = {'card', 'news-card', 'article-card', 'post-card', 'story-card', 'teaser', 'preview-card'}
_COLLECTIONS = {'feed', 'card-grid', 'cards', 'article-list', 'news-list', 'post-list', 'story-list'}
_BODY_FIELDS = {'article-body', 'article-content', 'entry-body', 'entry-content',
                'post-content', 'post-body', 'story-body', 'story-content', 'main-content'}
_WIDGET_ROLES = {'navigation', 'complementary', 'contentinfo', 'banner', 'menu', 'menubar'}

# A control occupies its own HTML block. Do not look for action words in
# sentences, extracted excerpts, or a structured article's prose.
_ACCESS_LABELS = {'pay-wall', 'login-required', 'requires-login', 'members-only',
                  'subscriber-only', 'subscribers-only', 'subscription-required', 'login-wall'}
_SCHEMA_PREFIXES = ('', 'https://schema.org/', 'http://schema.org/', 'schema:')
_AVAILABILITY = {prefix + 'isaccessibleforfree' for prefix in _SCHEMA_PREFIXES}
_EXAMPLES = {'q', 'blockquote', 'cite', 'pre', 'code', 'samp', 'kbd', 'textarea'}
_INLINE_STYLE = {'span', 'strong', 'b', 'em', 'i', 'u', 'small', 'mark', 's', 'sub', 'sup',
                 'q', 'cite', 'code', 'samp', 'kbd'}
_INLINE = _INLINE_STYLE | {'a', 'abbr', 'label', 'time', 'bdi', 'bdo', 'wbr'}
_SIDE = {'aside', 'nav', 'footer', 'menu', 'template', 'svg', 'canvas', 'iframe',
         'object', 'style', 'script'}


def _control_label(value, *, link, unfinished):
    """Classify one control after joining its inline formatting."""
    label = ''.join(value.casefold().split()).rstrip('.!。！')
    en = label.removeprefix('please')
    zh = label.removeprefix('請先').removeprefix('請')
    if not link and (en in ('login', 'signin') or zh in ('登入', '登錄')):
        return 'access_denied'
    access = ('subscribersonly', 'subscriberonly', 'membersonly', 'memberonly',
              '需要登入', '會員限定', '付費會員限定', '訂戶限定', '請先登入', '請先登錄')
    if label in access:
        return 'access_denied'
    action, _, purpose = en.partition('to')
    if purpose in ('read', 'continue', 'continuereading', 'unlock'):
        if action in ('login', 'signin', 'signup', 'subscribe'):
            return 'access_denied'
        if action == 'enablejavascript':
            return 'requires_js'
    if zh.startswith(('登入', '訂閱')):
        rest = zh[2:]
        for joiner in ('後', '以', '才能', '才可', '即可'):
            if rest.startswith(joiner) and rest[len(joiner):] in ('繼續', '閱讀', '查看', '繼續閱讀'):
                return 'access_denied'
    if en in ('enablejavascript', 'javascriptisrequired', 'javascriptrequired', 'javascriptisdisabled',
              'javascriptdisabled', 'requiresjavascript', 'requirejavascript'):
        return 'requires_js'
    for command in ('啟用javascript', '開啟javascript'):
        if zh.startswith(command) and zh[len(command):] in ('', '以繼續', '以閱讀'):
            return 'requires_js'
    # An implicitly closed primary can leave an access declaration joined
    # to unstructured text. This conflict only affects a competing schema.
    if unfinished and label.startswith(access):
        return 'conflict'
    return ''


class _Continued(str):
    """A text node immediately following inline formatting in the same paragraph."""


class _Access:
    """Observe independent controls before the excerpt selector can discard them."""

    def __init__(self):
        self.path = [('document', False, False, True, False)]
        self.parts = []
        self.denied = self.js = self.fallback = False
        self.noscript = 0
        self.join = False
        self.conflict = self.outside_link = False

    def start(self, tag, info, names, roles, primary, unrelated, hidden):
        parent, ignored, quoted, _, link = self.path[-1]
        if tag == 'input' and info.get('type', '').strip().lower() == 'password':
            self.denied = True
        props = info.get('itemprop', '').casefold().split()
        # Restriction markers in a different item or a secondary region
        # describe that region. Article headers can declare page access.
        side = unrelated or tag in _SIDE
        if not (ignored or side):
            if tag == 'meta':
                props += [info.get(key, '').strip().casefold() for key in ('name', 'property')]
            if not _AVAILABILITY.isdisjoint(props):
                keys = ('content', 'value') if tag in ('data', 'meter') else ('content',)
                if any(info.get(key, '').strip().casefold() in ('0', 'false') for key in keys):
                    self.denied = True
            # CSS identifiers are component names, including BEM wrappers.
            if (names & _ACCESS_LABELS or any('paywall' in name.split('-') for name in names)
                    or (primary and names & {'login', 'sign-in'})):
                self.denied = True
        if tag in _VOID:
            if tag == 'hr' and not ignored:
                self.flush()
            elif tag == 'br':
                # A line break is whitespace within a label, not a new control.
                self.join = False
                if not (ignored or quoted):
                    self.parts.append(' ')
            return
        if tag == 'noscript':
            self.noscript += 1
        if tag not in _INLINE_STYLE:
            self.join = False
        example = tag in _EXAMPLES or 'blockquote' in roles
        if example and not (ignored or quoted):
            if tag in _INLINE_STYLE:
                # An inline example belongs to its containing sentence.
                self.parts.append('\ufffc')
            else:
                self.flush()
        if not (ignored or quoted) and (side or hidden) and tag not in _INLINE:
            self.flush()
        ignored = ignored or side
        quoted = quoted or example or hidden
        boundary = not (ignored or quoted) and (
            tag not in _INLINE or primary or not _AVAILABILITY.isdisjoint(props)
            or not {'button', 'dialog', 'alert'}.isdisjoint(roles))
        if boundary:
            self.flush()
            if not _AVAILABILITY.isdisjoint(props):
                parent = 'availability'
            elif 'main' in roles:
                parent = 'main'
            else:
                parent = tag
        link = link or (tag == 'a' and 'href' in info and 'button' not in roles)
        self.path.append((parent, ignored, quoted, boundary, link))

    def data(self, data):
        block, ignored, quoted, _, link = self.path[-1]
        if not ignored and not quoted:
            self.parts.append(data)
            if self.noscript and data.strip():
                self.fallback = True
            self.outside_link |= not link and bool(data.strip())
        # Preserve actual spaces when typographic markup splits a word.
        if block in ('p', 'title', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            if self.join and data and not data[0].isspace():
                data = _Continued(data)
            self.join = bool(data and not data[-1].isspace())
        return data

    def end(self, tag, implicit=False):
        if tag == 'noscript':
            self.noscript -= 1
        if self.path[-1][3]:
            self.flush(implicit)
        if tag not in _INLINE_STYLE:
            self.join = False
        self.path.pop()

    def flush(self, implicit=False):
        self.join = False
        if not self.parts:
            return
        block = self.path[-1][0]
        raw = ''.join(self.parts).strip()
        self.parts.clear()
        link = not self.outside_link
        self.outside_link = False
        if not raw:
            return
        if block == 'availability':
            self.denied |= raw.casefold() in ('false', '0')
            return
        if block in ('document', 'html', 'body'):
            # Unwrapped app shells can place a separate prompt before a
            # placeholder. Only a complete initial instruction is considered.
            raw = raw.partition('. ')[0]
        signal = _control_label(raw, link=link, unfinished=block == 'main' and implicit)
        self.conflict |= signal == 'conflict'
        if signal == 'access_denied':
            self.denied = True
        elif signal == 'requires_js':
            self.js = True


def _is_component(token: str, primary: bool) -> bool:
    if token in ('more-stories', 'also-read', 'read-next'):
        return True
    # A sidebar position can describe the layout of the primary region.
    if primary and token in ('sidebar-left', 'sidebar-right'):
        return False
    parts = token.split('-', 8)
    start = 0
    while start < len(parts) - 1 and parts[start] in _PREFIXES:
        start += 1
    return (parts[start] in _COMPONENTS
            and all(part in _PARTS or part.isdecimal() for part in parts[start + 1:]))


def _names(labels):
    # Split camelCase before folding case, then normalize BEM separators.
    labels = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '-', labels)
    tokens = re.sub('[-_]+', '-', labels.lower()).split()
    return {re.sub(r'^side-bar(?=-|$)', 'sidebar', token) for token in tokens}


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
        self.declarations = []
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
            self.declarations.append((node, is_article or 'WebPage' in types))
            if not is_article:
                return
            self.metadata = True
            self.entries += 1
            refs = [node[k] for k in ('url', '@id', 'mainEntityOfPage') if k in node]
            if any(not _same_page(self.url, ref) for ref in refs):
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


def _document_ref(url, ref):
    """Compare local identifiers only. An invalid locator cannot prove another scope."""
    if not url or not isinstance(ref, str) or not ref or len(ref) > 2048 or re.search(r'[\s\\\x00-\x1f\x7f]', ref):
        return None
    try:
        page, target = urlsplit(url), urlsplit(urljoin(url, ref))
        if (target.scheme != 'https' or not target.hostname or target.username is not None
                or target.port not in (None, 443)):
            return None
        return (target.hostname.encode('idna') == page.hostname.encode('idna')
                and (target.path or '/') == (page.path or '/') and target.query == page.query)
    except (ValueError, UnicodeError):
        return None


def _fields(node, *names):
    """Recognise the same schema properties in compact and full IRI form."""
    for name in names:
        for prefix in _SCHEMA_PREFIXES:
            key = prefix + name
            if key in node:
                value = node[key]
                yield from value if isinstance(value, list) else (value,)


def _identifiers(node):
    for value in _fields(node, 'url', 'mainEntityOfPage'):
        if isinstance(value, dict):
            if '@id' in value:
                yield value['@id']
            yield from _fields(value, 'url')
        else:
            yield value


def _restricted(declarations, url):
    """Follow only document ownership edges in the already bounded JSON-LD."""
    pending, fragments = [], {}
    for node, primary in declarations:
        key = node.get('@id')
        if _document_ref(url, key):
            fragment = urlsplit(key).fragment
            if fragment:
                fragments.setdefault(fragment, []).append(node)
            else:
                primary = True
        if primary or any(_document_ref(url, ref) for ref in _identifiers(node)):
            pending.append(node)

    seen = set()
    while pending:
        node = pending.pop()
        key = node.get('@id') if isinstance(node, dict) else node
        if _document_ref(url, key):
            # Pop once for cycles and retain all declarations with the same id.
            pending.extend(fragments.pop(urlsplit(key).fragment, ()))
        if not isinstance(node, dict) or id(node) in seen:
            continue
        seen.add(id(node))
        refs = list(_identifiers(node))
        if '@id' in node:
            refs.append(node['@id'])
        if refs and all(_document_ref(url, ref) is False for ref in refs):
            continue  # Only disregard an unambiguously different document.
        for free in _fields(node, 'isAccessibleForFree'):
            if isinstance(free, dict):
                free = free.get('@value')
            if free is not True and free != 'true':
                return True
        pending.extend(_fields(node, 'hasPart', 'mainEntity', 'mainEntityOfPage'))
    return False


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
            space = ' ' if self.value and not isinstance(data, _Continued) else ''
            self.value = (self.value + space + part)[:self.limit]


class _Description:
    """Remember the end of a marked summary until the first paragraph closes."""
    def __init__(self, depth):
        self.depth = depth
        self.summary = _Buffer()
        self.paragraph = _Buffer()
        self.snapshot = None

    def start(self, node):
        if self.snapshot is None:
            return True
        if node.quoted:
            return False
        if (node.field and not self.depth) or (node.paragraph and not self.paragraph.value):
            self.depth = node.depth
        return True

    def append(self, data):
        if self.snapshot is None:
            self.summary.append(data)
        elif self.depth:
            self.paragraph.append(data)
        elif data.strip():
            return False  # An intervening passage breaks adjacency.
        return True

    def finish(self, depth, section):
        if self.depth != depth:
            return False
        if self.snapshot is None:
            if not self.summary.value or len(self.summary.value) == _SAMPLE:
                return True
            self.snapshot = section.text.value, section.plain.value, section.short.value
            self.depth = 0
            return False
        if self.paragraph.value == self.summary.value:
            # Only the immediately adjacent duplicate may be removed. Doing
            # this here leaves the remaining budget available for the tail.
            section.text.value, section.plain.value, section.short.value = self.snapshot
        return True


class _Section:
    """One story or region. A field inside it marks text, not another story."""
    def __init__(self, depth, kind, card=False, detached=False):
        self.depth = depth
        self.kind = kind
        self.card = card
        self.detached = detached
        self.pending_item = None
        self.text = _Buffer()
        self.plain = _Buffer()
        self.field = None
        self.field_depth = 0
        self.description = None
        self.fields = 0
        self.has_body = self.prose = False
        self.short = _Buffer(2 * _MIN_BODY)
        self.children = 0

    def flush_item(self):
        pending, self.pending_item = self.pending_item, None
        if pending:
            self.append(pending)

    def start_field(self, level):
        self.flush_item()
        if self.field is not None:
            return  # Nested hints describe the same text.
        if not self.fields and not self.prose and len(self.text.value) == _SAMPLE:
            # An unlabelled wrapper already exhausted the prefix. Keep the
            # first body sample independent, without resetting real prose.
            self.text = _Buffer()
        self.field_depth = level
        self.field = _Buffer()

    def finish_field(self):
        value = self.field.value
        if value:
            self.fields += 1
            self.has_body |= len(value) >= _MIN_BODY
        self.field = None
        self.field_depth = 0
        return value

    def append(self, data, metadata=False):
        if self.pending_item is not None and data.strip():
            self.flush_item()
        self.text.append(data)
        if self.field is not None:
            self.field.append(data)
        else:
            self.plain.append(data)
            self.short.append(data)
        lead = self.description
        if not lead:
            return
        if metadata and lead.snapshot is not None and not lead.paragraph.value:
            # If the first paragraph duplicates the abstract, keep the date
            # or byline which appeared between the two.
            lead.snapshot = self.text.value, self.plain.value, self.short.value
        elif not lead.append(data):
            self.description = None

    def include(self, child, value):
        # Preserve the one-short-child fallback for a heading or a lead.
        # Independent stories must never contribute to a sibling's length.
        if child.detached and value:
            # A lone row without list markup can be an editorial update.
            # Do not pool a run of detached entries into a synthetic article.
            self.pending_item = value if self.pending_item is None else ''
        if value and not child.card and self.kind in ('main', 'page'):
            self.children += 1
            if self.children == 1 and len(value) < _MIN_BODY:
                self.short.append(value)

    def excerpt(self):
        self.flush_item()
        if not self.fields and self.children == 1 and len(self.plain.value) < _MIN_BODY:
            return self.short.value
        # A short note at the end cannot replace a full unmarked prefix.
        if len(self.text.value) < _MIN_BODY <= len(self.plain.value):
            return self.plain.value
        # Paragraphs in one article may repeat the same instruction.
        # Without prose, standalone short fields cannot pool their lengths.
        if (self.fields > 1 and not self.has_body and not self.prose
                and len(self.plain.value) < _MIN_BODY):
            return self.plain.value
        return self.text.value


@dataclass
class _Boundary:
    depth: int
    article: bool
    main: bool
    field: bool
    paragraph: bool
    summary: bool
    quoted: bool
    card: bool
    detached: bool
    feed: bool
    in_body: bool
    destination: str
    narrative: bool = False
    index: bool = False


@dataclass
class _OutlineLevel:
    depth: int
    scope: int
    listed: bool = False
    row: int | None = None
    link: str = ''
    heading: int | None = None
    in_body: bool = False
    in_abstract: bool = False
    metadata: bool = False
    quoted: bool = False
    block: _Boundary | None = None
    current: _Boundary | None = None
    in_anchor: bool = False


@dataclass
class _Attribution:
    text: str
    block: _Boundary | None


@dataclass
class _Entry:
    root: _Boundary
    scope: int
    title_url: str
    links: int = 0
    described: bool = False
    content: bool = False

    def visit(self, node):
        self.links += node.destination == self.title_url
        self.described |= node.summary
        # An entry field can wrap just the abstract. Require independent
        # text in the owning story or field, not the field marker alone.
        owned = self.root.article or self.root.in_body or node.in_body
        self.content |= node.narrative and owned

    def finish(self, candidates):
        if self.content:
            return
        if self.described and self.links > 1:
            # The headline and continuation point to one other document.
            # This works even if the entry itself uses an article root.
            self.root.index = True
        elif self.described or self.links > 1 or not self.root.in_body:
            candidates.setdefault(self.scope, []).append(self)


class _ReadingOrder:
    """Keep a flat sequence of visible boundaries during the one HTML parse.

    A grid might wrap the entire list or just the caption of a single
    preview. A box enclosing one linked headline can expand that headline's
    range, but a box shared with another headline cannot.
    """
    def __init__(self):
        self.events = []
        self.path = [_OutlineLevel(0, -1)]
        self.headings = {}
        self.groups = {}
        self.boxes = {}

    def enter(self, level, tag, info, names, roles, properties, story, main, marked):
        parent = self.path[-1]
        pos = len(self.events)
        plain = tag in ('ol', 'ul', 'dl') or 'list' in roles
        feed = 'feed' in roles or (not plain and bool(names & _COLLECTIONS))
        listing = feed or plain or 'content-list' in names
        item = tag == 'li' or 'listitem' in roles or 'list-item' in names
        card = (bool(names & _CARDS)
                or (marked and parent.row is not None and not parent.in_body
                    and 'articlebody' not in properties))
        detached = ('listitem' in roles and tag != 'li' and not parent.listed and parent.row is None
                    and not (story or main or marked or card))
        if listing or story or main:
            path = _OutlineLevel(level, pos, listing)
        else:
            path = _OutlineLevel(level, parent.scope, parent.listed, parent.row)
        if item or card:
            path.row = pos
        destination = info.get('href', '').strip().partition('#')[0] if tag == 'a' else ''
        path.link = destination if tag == 'a' else parent.link
        path.in_anchor = tag == 'a' or parent.in_anchor
        path.heading = parent.heading
        if path.heading is None and (tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6')
                                     or 'heading' in roles or 'headline' in properties):
            path.heading = pos
        if path.listed and path.row is None and path.heading is None and tag in ('div', 'section'):
            self.boxes[level] = (pos, len(self.groups.get(path.scope, ())))
        path.quoted = (tag in ('blockquote', 'q', 'pre', 'figure') or 'blockquote' in roles
                       or (parent.quoted and not story))
        summary = 'abstract' in properties or 'description' in properties or 'doc-abstract' in roles
        path.in_body = marked or (parent.in_body and not (story or main or feed or names & _COLLECTIONS))
        path.in_abstract = summary or (parent.in_abstract and not story)
        path.metadata = (tag == 'time' or (parent.metadata and not story)
                         or bool(names & {'byline', 'dateline', 'post-date', 'published-date'})
                         or not {'author', 'datepublished', 'datemodified', 'dateline'}.isdisjoint(properties))
        node = _Boundary(level, story, main, marked, False, summary, path.quoted or item or listing,
                         card, detached, feed, path.in_body, destination)
        path.current = node
        if tag == 'p':
            path.block = node
        elif not story:
            path.block = parent.block
        self.events.append(node)
        self.path.append(path)

    def text(self, data):
        if not data.strip():
            return
        path = self.path[-1]
        if path.heading is not None:
            # Require a link covering the heading, not a reference beside it.
            previous = self.headings.setdefault(path.heading, path.link)
            if previous != path.link:
                self.headings[path.heading] = ''
        if path.metadata:
            self.events.append(_Attribution(data, path.block))
            return
        if path.block:
            # A p wrapping only a time or author never reaches this point.
            path.block.paragraph = True
        # Classify a visible run where it occurs, independently of the
        # paragraph used for lead matching. A digit can be a direction,
        # while a symbol after an anchor must not turn a teaser into prose.
        if (path.current and path.heading is None and not path.in_anchor and not path.in_abstract
                and any(c.isalnum() for c in data)):
            path.current.narrative = True
        self.events.append(data)

    def leave(self, level):
        if self.path[-1].depth != level:
            return
        path = self.path.pop()
        if path.heading is not None and self.events[path.heading].depth == level:
            link = self.headings.pop(path.heading, '')
            if link:
                row = path.row
                if row is None and path.scope >= 0 and self.events[path.scope].article:
                    row = path.scope
                self.groups.setdefault(path.scope, []).append((row, link, row is not None))
        if level in self.boxes:
            start, before = self.boxes.pop(level)
            titles = self.groups.get(path.scope, ())
            if len(titles) == before + 1 and not titles[-1][2]:
                titles[-1] = (start, titles[-1][1], False)
        self.events.append(level)

    def __iter__(self):
        entries = {}
        for scope, titles in self.groups.items():
            for start, target, _ in titles:
                if start is not None and start not in entries:
                    entries[start] = _Entry(self.events[start], scope, target)
        if not entries:
            return iter(self.events)

        # The owning row can be inferred only after its neighbours close.
        # Inspect its own evidence without borrowing nested rows' links.
        opened, candidates = [], {}
        for pos, event in enumerate(self.events):
            if pos in entries:
                opened.append(entries[pos])
            if not opened:
                continue
            if isinstance(event, _Boundary):
                opened[-1].visit(event)
            elif isinstance(event, int) and event == opened[-1].root.depth:
                opened.pop().finish(candidates)
        for group in candidates.values():
            if len({entry.title_url for entry in group}) > 1:
                for entry in group:
                    entry.root.index = True
        return iter(self.events)


class _Document(HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.articles = _Articles(url)
        self.title = _Buffer(161)
        self.visible = _Buffer()
        self.page = _Section(0, 'page')
        self.card = ''
        self.best = {'article': '', 'html': '', 'main': ''}
        self.access = _Access()
        self.hidden_primary = False
        self.sections = []
        self.order = _ReadingOrder()
        self.stack = []
        self.omitted = None
        self.in_title = None
        self.structured = False
        self.metadata = False

    def _current(self):
        return self.sections[-1] if self.sections else self.page

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 128 or len(attrs) > 120:
            raise ValueError('Excessive markup')
        info = {k: v or '' for k, v in attrs}
        if tag == 'meta':
            key = (info.get('name') or info.get('property', '')).lower()
            if key in ('description', 'og:description') and info.get('content', '').strip():
                self.metadata = True
        roles = info.get('role', '').lower().split()
        labels = info.get('class', '') + ' ' + info.get('id', '')
        names = _names(labels)
        components = names
        if tag in ('section', 'div', 'ol', 'ul') and 'aria-label' in info:
            components = names | _names('-'.join(info['aria-label'].split()))
        properties = info.get('itemprop', '').lower().split()
        marked = bool(names & _BODY_FIELDS) or 'articlebody' in properties
        types = {_SCHEMA.sub('', t) for t in info.get('itemtype', '').split()}
        story = tag == 'article' or 'article' in roles or not types.isdisjoint(_ARTICLE_TYPES)
        main = tag == 'main' or 'main' in roles
        root = tag in ('html', 'body')
        primary = root or story or main or marked
        widget = (not _WIDGET_ROLES.isdisjoint(roles)
                  or (not root and any(_is_component(name, primary) for name in components)))
        hidden = ('hidden' in info or info.get('aria-hidden', '').strip().lower() == 'true'
                  or _HIDDEN.search(info.get('style', '')))
        if (not types.isdisjoint(_ARTICLE_TYPES) and 'itemscope' in info
                and _document_ref(self.articles.url, info.get('itemid')) is False):
            widget = True
        self.access.start(tag, info, names, roles, primary, widget, hidden)
        if tag in _VOID:
            return
        self.stack.append(tag)
        if self.omitted is not None:
            return
        level = len(self.stack)
        if hidden:
            # A schema excerpt elsewhere in the page cannot establish visibility.
            if primary:
                self.hidden_primary = True
            self.omitted = level
        elif widget:
            self.omitted = level
        elif tag in _OMIT:
            self.omitted = level
            self.structured = (tag == 'script' and 'src' not in info
                               and info.get('type', '').split(';')[0].strip().lower() == 'application/ld+json')
        elif tag == 'title':
            self.in_title = level
        elif not root:
            self.order.enter(level, tag, info, names, roles, properties, story, main, marked)

    def _read_sections(self):
        for item in self.order:
            if isinstance(item, str):
                self._current().append(item)
            elif isinstance(item, _Attribution):
                self._current().append(item.text, metadata=not (item.block and item.block.paragraph))
            elif isinstance(item, int):
                self._finish_section(item)
            else:
                self._start_section(item)

    def _start_section(self, node):
        parent = self._current()
        level = node.depth
        if node.article and parent.description:
            parent.description = None
        if (node.index or node.feed or node.article or node.card or node.detached
                or ((node.field or node.main) and parent is self.page)):
            kind = 'article' if node.article else 'main' if node.main else 'html'
            if node.index or parent.kind == 'index':
                kind = 'index'
            elif node.feed or (parent.kind == 'feed' and not node.article):
                kind = 'feed'
            secondary = node.card or node.detached or parent.card or parent.kind == 'feed'
            self.sections.append(_Section(level, kind, secondary, node.detached))
        section = self._current()
        if section.description:
            if not section.description.start(node):
                section.description = None
        elif (section.kind == 'article' and not section.fields
              and not section.prose and node.summary and not node.quoted):
            section.description = _Description(level)
        if node.field:
            section.start_field(level)
        if node.paragraph and (section.kind == 'article' or section.field_depth in (0, level)):
            section.prose = True

    def _finish_section(self, level):
        section = self._current()
        if section.description and section.description.finish(level, section):
            section.description = None
        if section.field_depth == level:
            section.finish_field()
        if section.depth != level:
            return
        self.sections.pop()
        text = section.excerpt()
        # Access checks ran independently before display filtering.
        if section.kind in ('index', 'feed'):
            return
        if section.card:
            if len(text) > len(self.card):
                self.card = text
        elif len(text) > len(self.best[section.kind]):
            self.best[section.kind] = text
        self._current().include(section, text)

    def handle_endtag(self, tag, *, implicit=False):
        if tag not in self.stack:
            return
        while self.stack:
            level = len(self.stack)
            closed = self.stack.pop()
            self.access.end(closed, implicit or tag != closed)
            if self.omitted == level:
                self.omitted = None
                self.structured = False
            if self.in_title == level:
                self.in_title = None
            self.order.leave(level)
            if closed == tag:
                break

    def handle_data(self, data):
        data = self.access.data(data)
        if self.structured:
            self.articles.add(data)
        elif self.omitted is not None:
            return
        elif self.in_title is not None:
            self.title.append(data)
        else:
            self.visible.append(data)
            self.order.text(data)

    def _visible_candidate(self):
        # Prefer a semantic article, then an explicit body field, then main.
        # A short teaser may otherwise hide a much longer section.
        valid = [(name, text) for name, text in self.best.items() if len(text) >= _MIN_BODY]
        if not valid:
            fallback = self.page.excerpt()
            return 'html', fallback if len(fallback) >= _MIN_BODY else self.card
        first = len(valid[0][1])
        if first < 300:
            for candidate in valid[1:]:
                if len(candidate[1]) >= max(300, first * 2):
                    return candidate
        return valid[0]

    def result(self):
        while self.stack:
            self.handle_endtag(self.stack[-1], implicit=True)
        self.access.flush()
        title, visible, articles = self.title.value, self.visible.value, self.articles
        if (self.access.denied or _restricted(articles.declarations, articles.url)
                or (self.access.conflict and articles.selected())):
            return Extract('access_denied')
        if self.access.js:
            return Extract('requires_js')
        self._read_sections()
        static = self._visible_candidate()
        # A noscript fallback calls for visible text. A schema alone cannot
        # distinguish a real static article from an application placeholder.
        structured = '' if self.access.fallback or self.hidden_primary else articles.selected()
        choices = (('json-ld', structured), static)
        for source, body in choices:
            if len(body) >= _MIN_BODY:
                value = ('Page title: ' + title[:160] + '\n' if title else '') + body
                return Extract('html', value[:MAX_EXTRACTED_CHARS], source,
                               len(value) > MAX_EXTRACTED_CHARS or len(title) > 160)
        if self.access.fallback:
            return Extract('requires_js')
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
