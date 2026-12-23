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

# Only component identifiers and schema properties carry access declarations.
# Rendered prose, including the spelling of a button or title, never does.
_ACCESS_LABELS = {'pay-wall', 'login-required', 'requires-login', 'members-only',
                  'subscriber-only', 'subscribers-only', 'subscription-required', 'login-wall'}
_SCHEMA_PREFIXES = ('', 'https://schema.org/', 'http://schema.org/', 'schema:')
_AVAILABILITY = {prefix + 'isaccessibleforfree' for prefix in _SCHEMA_PREFIXES}
_EXAMPLES = {'q', 'blockquote', 'cite', 'pre', 'code', 'samp', 'kbd', 'textarea'}
_INLINE_STYLE = {'span', 'strong', 'b', 'em', 'i', 'u', 'small', 'mark', 's', 'sub', 'sup',
                 'q', 'cite', 'code', 'samp', 'kbd'}
_SIDE = {'aside', 'nav', 'footer', 'menu', 'template', 'svg', 'canvas', 'iframe',
         'object', 'style', 'script'}


class _Continued(str):
    """A text node immediately following inline formatting in the same paragraph."""


@dataclass
class _Listing:
    """A linked summary and a normal row can coexist in a list of directions."""
    competing: bool = False
    ordinary: bool = False


@dataclass
class _Row:
    visible: bool = False
    link: bool = False
    body: bool = False


@dataclass
class _Owner:
    """Ownership of visible prose is independent of excerpt length or order of selection."""
    story: bool
    parent: _Owner | None
    text: bool = False
    paragraph: bool = False
    child_story: bool = False
    unclosed: bool = False
    summary: bool = False
    fields: set[str] = field(default_factory=set)
    common_marker: set[str] | None = None
    trailing: _Listing | None = None

    def observe(self, paragraph):
        self.text = True
        self.paragraph |= paragraph
        # Resumed prose belongs to this owner. A list inside the prose cannot
        # replace it or claim to be the rest of the article.
        self.trailing = None

    def unresolved(self, structured, published):
        # Paragraphs attached to the outer layout cannot be assumed to belong
        # to the separate story nested in it.
        if not self.story and self.paragraph and self.child_story:
            return True
        # A linked collection that claims the tail of a body, without an
        # independently identified story or local rows, is a competing source.
        if (self.text and self.trailing and self.trailing.competing
                and not self.trailing.ordinary and not self.child_story):
            return True
        # A paragraph and a separate container both claiming to be the whole
        # body via styling alone lack a shared semantic body declaration.
        if self.fields == {'paragraph', 'region'} and not self.common_marker:
            return True
        if not structured:
            return False
        if self.unclosed:
            return True
        # A layout paragraph has no demonstrated connection to a separate
        # structured article. It can be an interstitial instead of prose.
        if not self.story and self.paragraph and not self.fields:
            return True
        # A summary and a separate body may just be a preview. An explicit
        # same-page public declaration resolves this uncertainty only.
        if self.summary and self.fields and not published:
            return True
        # In a generic main, independent body regions don't identify the
        # article whose full text the schema offers.
        return not self.story and {'region', 'articleBody'} <= self.fields


@dataclass
class _Paragraph:
    """Only prose on both sides can establish an inline non-modal example."""
    text: bool = False
    pending: bool = False


@dataclass
class _Scope:
    block: str = 'document'
    owner: _Owner | None = None
    availability: list | None = None
    excluded: bool = False
    same_page: bool = False
    hidden: bool = False
    example: bool = False
    chrome: bool = False
    fallback: bool = False
    link: bool = False
    paragraph: _Paragraph | None = None
    in_alert: bool = False
    form: bool = False
    inert: bool = False
    listing: _Listing | None = None
    row: _Row | None = None
    claimed: bool = False


class _Access:
    """Observe the entire bounded DOM before choosing or clipping an excerpt."""

    def __init__(self, url):
        self.url = url
        self.path = [_Scope()]
        self.owners = []
        self.denied = self.fallback = self.join = False
        self.detached = self.loose = self.heading = self.account = False
        self.unwrapped = self.static_paragraph = False

    def _declaration(self, tag, info, names, props, primary):
        if (names & _ACCESS_LABELS or any('paywall' in name.split('-') for name in names)
                or (primary and names & {'login', 'sign-in'})):
            self.denied = True
        if tag == 'meta':
            props += [info.get(key, '').strip().casefold() for key in ('name', 'property')]
        if not _AVAILABILITY.isdisjoint(props):
            keys = ('content', 'value') if tag in ('data', 'meter') else ('content',)
            values = [info[key].strip().casefold() for key in keys if key in info]
            if values:
                self.denied |= any(v not in ('true', '1') for v in values)
            elif tag not in _VOID:
                return []
        return self.path[-1].availability

    def _region(self, current, tag, info, roles, props, story, main, marked, markers):
        parent = self.path[-1]
        # Modal or independent overlays take precedence even in a site header.
        modal = info.get('aria-modal', '').strip().lower() == 'true' or tag == 'dialog'
        overlay = not {'dialog', 'alertdialog'}.isdisjoint(roles)
        if modal or (not current.example and overlay):
            self.denied = True
        if 'alert' in roles and not current.example:
            paragraph = parent.paragraph
            if paragraph is None or not paragraph.text or not parent.owner:
                self.denied = True
            else:
                paragraph.pending = True
                current.in_alert = True
        if current.example:
            return
        # Inert form text is never a body. Active controls and submission
        # endpoints matter even when the form label itself says nothing.
        if (tag == 'button' or 'button' in roles or (tag == 'form' and 'action' in info)
                or (current.form and tag in ('input', 'select', 'textarea'))):
            if current.chrome:
                self.account = True
            else:
                self.denied = True
        if current.chrome:
            return

        summary = not {'description', 'abstract'}.isdisjoint(props) or 'doc-abstract' in roles
        if tag in ('ul', 'ol') or not {'list', 'feed'}.isdisjoint(roles):
            current.listing = _Listing()
            current.row = None
        elif tag == 'li' or 'listitem' in roles or (current.listing and not current.row):
            current.listing = current.listing or _Listing()
            current.row = _Row()
        if current.listing:
            current.claimed = summary or marked or (current.row is parent.row and parent.claimed)
            return

        if story or main or (marked and parent.owner is None):
            current.owner = _Owner(story, parent.owner)
            self.owners.append(current.owner)
        if current.owner:
            current.owner.summary |= summary
            # Nested fields refine a single region. A shared component
            # identifier also ties sibling blocks to the same body.
            nested = parent.claimed and current.owner is parent.owner
            current.claimed = marked or nested
            if marked and not nested:
                shape = 'paragraph' if current.paragraph else 'region'
                current.owner.fields.add('articleBody' if 'articlebody' in props else shape)
                shared = current.owner.common_marker
                current.owner.common_marker = markers if shared is None else shared & markers

    def start(self, tag, info, names, roles, story, main, marked, unrelated, hidden):
        parent = self.path[-1]
        if tag == 'input' and info.get('type', '').strip().lower() == 'password':
            if parent.inert:
                # A closed login UI cannot vouch for an unseen body.
                self.account = True
            else:
                self.denied = True
        closed = tag == 'dialog' and 'open' not in info
        header = tag == 'header' or 'banner' in roles
        current = _Scope(
            block=parent.block if tag in _INLINE_STYLE or tag in ('a', 'abbr', 'bdi', 'bdo') else tag,
            owner=parent.owner, listing=parent.listing, row=parent.row,
            excluded=parent.excluded or tag in _SIDE or (unrelated and not header),
            hidden=bool(parent.hidden or hidden or closed),
            inert=parent.inert or tag == 'template' or closed,
            in_alert=parent.in_alert,
            form=parent.form or tag == 'form',
            example=parent.example or tag in _EXAMPLES or 'blockquote' in roles,
            chrome=parent.chrome or header,
            fallback=parent.fallback or tag == 'noscript',
            link=parent.link or (tag == 'a' and 'href' in info),
            paragraph=_Paragraph() if tag == 'p' or 'paragraph' in roles else parent.paragraph)
        # A secondary item normally has its own disclosures. A same-page
        # itemid explicitly ties them back to this document, even in a sidebar.
        if 'itemscope' in info and 'itemid' in info:
            current.same_page = _document_ref(self.url, info['itemid']) is True
        elif parent.excluded == current.excluded:
            current.same_page = parent.same_page
        if current.same_page or not current.excluded:
            props = info.get('itemprop', '').casefold().split()
            primary = story or main or marked or tag in ('html', 'body')
            current.availability = self._declaration(tag, info, names, props, primary)
            if not (current.excluded or current.hidden or current.fallback):
                self._region(current, tag, info, roles, props, story, main, marked, names & _BODY_FIELDS)
        if tag not in _INLINE_STYLE:
            self.join = False
        if tag not in _VOID:
            self.path.append(current)

    def data(self, data):
        scope = self.path[-1]
        if scope.availability is not None:
            scope.availability.append(data)
        elif data.strip() and not (scope.hidden or scope.excluded or scope.form):
            if scope.fallback:
                self.fallback = True
            elif scope.row:
                scope.row.visible = True
                scope.row.link |= scope.link
                scope.row.body |= scope.claimed and not scope.link
            elif scope.chrome or (scope.link and not scope.paragraph):
                self.account = True
            elif scope.owner:
                if scope.paragraph and not scope.in_alert:
                    scope.paragraph.text = True
                    scope.paragraph.pending = False
                scope.owner.observe(scope.paragraph is not None)
            elif scope.block in ('title', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                self.heading = True
            elif scope.paragraph or scope.block == 'section':
                self.detached = True
                self.static_paragraph |= scope.paragraph is not None
            elif not scope.listing:
                self.loose = True
                self.unwrapped |= scope.block in ('document', 'html', 'body')
        if scope.block in ('p', 'title', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'th', 'td', 'dt', 'dd', 'blockquote'):
            if self.join and data and not data[0].isspace():
                data = _Continued(data)
            self.join = bool(data and not data[-1].isspace())
        return data

    def end(self, tag, implicit=False):
        scope = self.path.pop()
        parent = self.path[-1]
        if scope.paragraph is not parent.paragraph and scope.paragraph and scope.paragraph.pending:
            self.denied = True
        if scope.availability is not None and scope.availability is not parent.availability:
            self.denied |= ''.join(scope.availability).strip().casefold() not in ('true', '1')
        if scope.row and scope.row.visible and scope.row is not parent.row:
            if scope.row.link and scope.row.body:
                scope.listing.competing = True
            else:
                scope.listing.ordinary = True
        if scope.listing and scope.listing is not parent.listing and scope.owner:
            if scope.listing.competing or scope.listing.ordinary:
                scope.owner.trailing = scope.listing
        if scope.owner and scope.owner is not parent.owner:
            scope.owner.unclosed = implicit
            if scope.owner.text and parent.owner:
                parent.owner.observe(False)
                parent.owner.child_story |= scope.owner.story and scope.owner.paragraph
        if tag not in _INLINE_STYLE:
            self.join = False

    def stop(self, structured, published):
        """Resolve explicit restrictions first, then conflicts between visible sources."""
        if self.denied:
            return 'access_denied'
        if self.fallback and not any(o.story and o.paragraph for o in self.owners):
            # A static document made of paragraphs can stand on its own.
            # Never let that exception release a competing schema or layout.
            if not self.static_paragraph or structured or self.owners or self.loose:
                return 'requires_js'
        # HTML with only loose text, even after a title, has no identifiable
        # body. The text/plain transport has a separate, explicit contract.
        if self.unwrapped and not self.owners:
            return 'access_denied'
        # Unattributed paragraphs stand apart from an independently claimed
        # body. Loose text is also ambiguous between competing main and story.
        if self.detached and (self.owners or structured or self.loose):
            return 'access_denied'
        story = any(o.story and o.text for o in self.owners)
        if self.loose and (structured or (story and any(not o.story and o.text for o in self.owners))):
            return 'access_denied'
        if structured:
            # A title or account area cannot stand in for the missing article.
            if not story and (self.account or (self.heading and not published)):
                return 'access_denied'
            # Independent main and story roots cannot both own this schema.
            if (any(o.story and o.parent is None for o in self.owners)
                    and any(not o.story and o.parent is None for o in self.owners)):
                return 'access_denied'
        if any(o.unresolved(structured, published) for o in self.owners):
            return 'access_denied'
        return ''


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
        self.bound = self.published = False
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
            refs = list(_locators(node))
            if any(_document_ref(self.url, ref) is not True for ref in refs):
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
                self.published = self.bound and _published(node)

    def selected(self):
        # Without identifiers, even a single usable body in a collection may
        # belong to a different story. Prefer visible text in that case.
        return self.body if self.matches == 1 and (self.bound or self.entries == 1) else ''


def _reject_constant(_):
    raise ValueError('Invalid JSON constant')


def _blank_id(ref):
    # A JSON-LD blank node has a local identity, never a navigable path.
    return isinstance(ref, str) and ref.startswith('_:')


def _document_ref(url, ref):
    """Compare local identifiers only. An invalid locator cannot prove another scope."""
    if _blank_id(ref):
        return None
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


def _values(value):
    """Unwrap bounded JSON-LD containers only along an explicit schema edge."""
    if isinstance(value, list):
        if not value:
            yield None  # An empty identifier is not the absence of a field.
        for item in value:
            yield from _values(item)
    elif isinstance(value, dict) and ('@list' in value or '@set' in value):
        if value.keys() - {'@list', '@set', '@index'}:
            yield value
        for key in ('@list', '@set'):
            if key in value:
                yield from _values(value[key])
    else:
        yield value


def _fields(node, *names):
    """Recognise the same schema properties in compact and full IRI form."""
    for name in names:
        for prefix in _SCHEMA_PREFIXES:
            key = prefix + name
            if key in node:
                yield from _values(node[key])


def _published(node):
    for value in _fields(node, 'isAccessibleForFree'):
        if isinstance(value, dict):
            value = value.get('@value')
        if value is True or value == 'true':
            return True
    return False


def _identifiers(node):
    for value in _fields(node, 'url', 'mainEntityOfPage'):
        if isinstance(value, dict):
            ids = list(_fields(value, 'url'))
            if '@id' in value:
                ids.append(value['@id'])
            yield from ids or (None,)
        else:
            yield value


def _locators(node):
    # A recommendation excluded from access checks can never become
    # an unbound article through a different spelling of the same property.
    if '@id' in node and not _blank_id(node['@id']):
        yield node['@id']
    yield from _identifiers(node)


def _restricted(declarations, url):
    """Follow only document ownership edges in the already bounded JSON-LD."""
    def identity(ref):
        if _blank_id(ref):
            return ('blank', ref)
        if _document_ref(url, ref):
            return ('document', urlsplit(ref).fragment)
        return None

    pending, definitions = [], {}
    for node, primary in declarations:
        key = identity(node.get('@id'))
        if key == ('document', ''):
            primary = True
        elif key is not None:
            definitions.setdefault(key, []).append(node)
        if primary or any(_document_ref(url, ref) for ref in _identifiers(node)):
            pending.append(node)

    seen = set()
    while pending:
        node = pending.pop()
        key = identity(node.get('@id') if isinstance(node, dict) else node)
        if key is not None:
            # Pop once for cycles and retain all declarations with the same id.
            pending.extend(definitions.pop(key, ()))
        if not isinstance(node, dict) or id(node) in seen:
            continue
        seen.add(id(node))
        refs = list(_locators(node))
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
        self.access = _Access(url)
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
        self.access.start(tag, info, names, roles, story, main, marked, widget, hidden)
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
        title, visible, articles = self.title.value, self.visible.value, self.articles
        if _restricted(articles.declarations, articles.url):
            return Extract('access_denied')
        stop = self.access.stop(bool(articles.selected()), articles.published)
        if stop:
            return Extract(stop)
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
