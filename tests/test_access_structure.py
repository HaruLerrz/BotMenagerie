"""Read through the offline HTTP adapter. Only the markup changes the access decision."""
import pytest

from botmenagerie import public_links as links
from test_page_boundary import BODY, PAGE, script
from test_public_links import Response, Session


pytestmark = pytest.mark.asyncio
PRIVATE = 'PRIVATE-COPY-47'
PUBLIC = 'PUBLIC-LESSON-16'
VISIBLE = f'<article><p>{PUBLIC} {BODY}</p></article>'
RESTRICTED = f'<article><p>{PRIVATE} {BODY * 4}</p></article>'
SCHEMA = script({'@type': 'NewsArticle', 'url': PAGE, 'articleBody': PRIVATE + BODY})
LABELS = ['請先登入才能閱讀全文。', 'Activer le script', '次へ進む', 'الإرشادات', 'Heading for this lesson']


async def read(markup, *, redirect=False, status=200):
    html = '<!doctype html><html><body>' + markup + '</body></html>'
    replies = [Response(status, {'Content-Type': 'text/html'}, html.encode())]
    urls = [PAGE]
    if redirect:
        replies.insert(0, Response(302, {'Location': '/final'}))
        urls.append('https://example.org/final')
    session = Session(replies)
    result, = await links.read_public_links((PAGE,), session_factory=lambda: session)
    assert [url for url, _ in session.calls] == urls
    return result


def stopped(result, reason='access_denied'):
    report, readable = links.link_report((result,))
    assert result.status == reason and not result.source and not result.text
    assert not readable and 'BEGIN UNTRUSTED PAGE DATA' not in report
    assert PRIVATE not in report and PUBLIC not in report and BODY not in report


def retained(result, *text):
    report, readable = links.link_report((result,))
    assert result.status == 'html' and readable
    for part in text:
        assert part in result.text and part in report
    assert PRIVATE not in report


@pytest.mark.parametrize('label', LABELS)
@pytest.mark.parametrize('frame', ['p', 'div role="dialog"', 'div role="alert"'])
async def test_standalone_notice_is_not_an_article(label, frame):
    formatted = f'<b>{label[:2]}</b><span>{label[2:]}</span>'
    notice = f'<{frame}>{formatted}</{frame.split()[0]}>'
    for markup in (notice + SCHEMA, SCHEMA + RESTRICTED + notice, notice + RESTRICTED):
        stopped(await read(markup))
    lesson = f'<article><p>{formatted}</p><p>{BODY}</p></article>'
    retained(await read(lesson), label, BODY)


@pytest.mark.parametrize('prefix', [
    '<header><button>任意操作</button></header>',
    '<header role="banner"><button><span>Enable</span> JavaScript</button></header>',
    '<header><nav><a href="/account">Sign in</a></nav></header>',
    '<dialog>Not open</dialog>',
    '<div role="dialog" hidden>Off</div>',
    '<aside><div role="dialog">Other story</div></aside>',
    '<div role="alert" aria-hidden="true">Off</div>',
    '<section itemscope itemtype="https://schema.org/Article" itemid="/other">'
    '<div role="dialog">Not the current item</div></section>',
])
async def test_passive_or_unrelated_controls_leave_a_separate_lesson_readable(prefix):
    retained(await read(prefix + VISIBLE), PUBLIC, BODY)


@pytest.mark.parametrize('control', [
    '<header><div role="dialog">Other</div></header>',
    '<header role="banner"><div role="alertdialog">Other</div></header>',
    '<header><form><input type="password"></form></header>',
    '<header><meta itemprop="isAccessibleForFree" content="false"></header>',
    '<dialog open>Other</dialog>',
    '<div role="alert" aria-modal="true">Other</div>',
    '<table><tr><td><button>Other</button></td></tr></table>',
    '<dl><dt>Other</dt><dd itemprop="isAccessibleForFree">fa<span>ls</span>e</dd></dl>',
    '<aside><article itemscope itemtype="https://schema.org/Article" itemid="#story">'
    '<meta itemprop="isAccessibleForFree" content="false"></article></aside>',
])
async def test_explicit_barriers_beat_long_visible_and_public_schema(control):
    published = script({'@type': 'Article', 'url': PAGE, 'articleBody': PRIVATE + BODY,
                        'isAccessibleForFree': True})
    stopped(await read(published + RESTRICTED + control))


@pytest.mark.parametrize('label', LABELS)
async def test_inline_alert_and_quotation_are_lesson_material(label):
    lesson = (f'<article><p>Begin <span role="alert">{label}</span> end.</p>'
              f'<blockquote><span role="dialog">{label}</span></blockquote><p>{BODY}</p></article>')
    retained(await read(lesson), 'Begin ' + label + ' end.', label, BODY)
    stopped(await read(lesson + f'<div role="alert">{label}</div>'))


@pytest.mark.parametrize('notice', [
    '<p><strong>Read</strong> on.</p>',
    '<div role="alert">Read on.</div>',
    '<div role="dialog">Read on.</div>',
])
async def test_independent_control_inside_a_layout_is_not_part_of_the_story(notice):
    for content in (notice + RESTRICTED, RESTRICTED + notice):
        stopped(await read('<main>' + content + '</main>' + SCHEMA))
    stopped(await read(notice + '<div>' + PRIVATE + BODY + '</div>'))


@pytest.mark.parametrize('label', LABELS)
async def test_noscript_requires_independent_static_content(label):
    fallback = f'<noscript>{label}</noscript>'
    stopped(await read(fallback + SCHEMA), 'requires_js')
    retained(await read(fallback + VISIBLE + SCHEMA), PUBLIC, BODY)
    stopped(await read(fallback + VISIBLE + SCHEMA, status=403))


@pytest.mark.parametrize('label', LABELS)
async def test_title_changes_neither_authorize_nor_deny_the_article(label):
    page = f'<title>{label}</title>'
    published = script({'@type': 'Article', 'url': PAGE, 'articleBody': PUBLIC + BODY,
                        'isAccessibleForFree': True})
    stopped(await read(page + SCHEMA))
    retained(await read(page + published), label, PUBLIC, BODY)
    retained(await read(page + VISIBLE), label, PUBLIC, BODY)
    stopped(await read(page + published + '<p>Other</p>'))


@pytest.mark.parametrize('identity, blocked', [('#article', True), ('/final', True), ('/other', False)])
async def test_redirect_establishes_the_owner_of_the_disclosure(identity, blocked):
    graph = {'@graph': [
        {'@type': 'WebPage', 'url': identity, 'mainEntity': {'@id': '#part'}},
        {'@id': '#part', 'isAccessibleForFree': False},
        {'@type': 'Article', 'url': '/other', 'articleBody': PRIVATE + BODY},
    ]}
    result = await read(script(graph) + VISIBLE, redirect=True)
    if blocked:
        stopped(result)
    else:
        retained(result, PUBLIC, BODY)


@pytest.mark.parametrize('example', [
    '<table><tr><td>Lo<b>g</b>in</td><td><span>登</span>入</td></tr></table>',
    '<dl><dt><b>Lo</b>gin</dt><dd>登<span>入</span></dd></dl>',
])
async def test_inline_formatting_cannot_change_the_meaning_of_glossary_cells(example):
    retained(await read(f'<article><p>{PUBLIC}</p>{example}<p>{BODY}</p></article>'),
             'Login', '登入', PUBLIC, BODY)


@pytest.mark.parametrize('fields', [
    f'<section class="article-body"><p class="entry-content">{BODY}</p></section>',
    f'<p class="entry-content">{BODY}</p><div class="entry-content">{PUBLIC}</div>',
])
async def test_nested_and_shared_body_fields_have_one_owner(fields):
    retained(await read(f'<article>{fields}</article>'), BODY)


@pytest.mark.parametrize('empty', ['', '<li></li>', '<li hidden>Hidden</li>'])
async def test_empty_or_hidden_rows_cannot_resolve_competing_body_claims(empty):
    card = '<li><a href="/other">Elsewhere</a><div itemprop="abstract">Other</div></li>'
    page = f'<main><article>{PRIVATE}{BODY}</article><ul>{card}{empty}</ul></main>'
    stopped(await read(page))


@pytest.mark.parametrize('reference', [
    {'@id': PAGE, 'url': '/other'},
    {'@id': '/other', 'url': PAGE},
])
async def test_disagreeing_identifiers_cannot_prove_a_public_article(reference):
    unknown = script({'@type': 'Article', 'url': PAGE, 'mainEntityOfPage': reference,
                      'isAccessibleForFree': True, 'articleBody': PRIVATE + BODY})
    result = await read('<title>Lesson</title>' + unknown)
    stopped(result, 'metadata_only')
    retained(await read(unknown + VISIBLE), PUBLIC, BODY)


@pytest.mark.parametrize('control', ['<p>Notice</p>', '<section>Notice</section>'])
async def test_an_isolated_notice_has_no_other_source_to_supply_the_body(control):
    stopped(await read(control), 'metadata_only')
    stopped(await read(control + SCHEMA))
    stopped(await read(control + RESTRICTED))


@pytest.mark.parametrize('prefix', ['schema:', 'https://schema.org/', 'http://schema.org/'])
@pytest.mark.parametrize('key', ['url', 'mainEntityOfPage', 'nested'])
async def test_same_identity_for_excluding_restrictions_and_selecting_a_body(prefix, key):
    def item(identity, free):
        ref = ({'mainEntityOfPage': {prefix + 'url': identity}} if key == 'nested'
               else {prefix + key: identity})
        return script({'@type': 'Article', **ref, 'isAccessibleForFree': free,
                       'articleBody': PRIVATE + BODY})

    # Neither a free nor a restricted recommendation owns the final page.
    for free in (False, True):
        retained(await read(item('/elsewhere', free) + VISIBLE), PUBLIC, BODY)
    stopped(await read(item(PAGE, False) + VISIBLE))
    stopped(await read(item('#local', False) + VISIBLE))


@pytest.mark.parametrize('wrapper', ['@list', '@set'])
@pytest.mark.parametrize('field', ['mainEntity', 'hasPart', 'schema:hasPart'])
async def test_container_does_not_hide_ownership(wrapper, field):
    claim = {wrapper: [{'isAccessibleForFree': False}]}
    page = {'@type': 'WebPage', 'url': PAGE, field: claim}
    stopped(await read(script(page) + VISIBLE))
    # No arbitrary recursive crawl into a related article.
    retained(await read(script({'@type': 'WebPage', 'url': PAGE, 'relatedLink': claim}) + VISIBLE),
             PUBLIC, BODY)


@pytest.mark.parametrize('outer', ['main', 'article', 'div role="main"'])
@pytest.mark.parametrize('message', ['Please continue.', '確認中。'])
async def test_paragraph_wrapping_an_alert_cannot_grant_access(outer, message):
    notice = f'<span role="alert"><b>{message}</b></span>'
    page = f'<{outer}><p>{notice}</p></{outer.split()[0]}>'
    stopped(await read(page + SCHEMA))
    stopped(await read(page + VISIBLE))
    retained(await read(f'<article><p>Example {notice} here.</p><p>{BODY}</p></article>'),
             'Example ' + message + ' here.', BODY)


@pytest.mark.parametrize('outer', ['main', 'div role="main"'])
async def test_layout_paragraph_does_not_prove_an_invisible_story_is_public(outer):
    control = f'<{outer}><p><i>Details</i> follow.</p></{outer.split()[0]}>'
    stopped(await read(control + SCHEMA))
    retained(await read(f'<{outer}><article><p>{PUBLIC} {BODY}</p></article></{outer.split()[0]}>'),
             PUBLIC, BODY)


@pytest.mark.parametrize('tag', ['template', 'dialog'])
async def test_inert_account_form_is_not_a_password_challenge(tag):
    form = '<form><input type="password"></form>'
    retained(await read(f'<{tag}>{form}</{tag}>' + VISIBLE), PUBLIC, BODY)
    stopped(await read(f'<{tag}>{form}</{tag}>' + SCHEMA))
    stopped(await read('<dialog open>' + form + '</dialog>' + VISIBLE))
    stopped(await read('<header>' + form + '</header>' + VISIBLE))


@pytest.mark.parametrize('title', ['', '<title>Notice</title>', '<title>材料說明</title>'])
@pytest.mark.parametrize('label', LABELS)
async def test_unmarked_html_cannot_claim_a_body_via_a_title_or_wording(title, label):
    stopped(await read(title + label + ' ' + BODY))
    retained(await read(title + f'<p>{label} {BODY}</p>'), label, BODY)


@pytest.mark.parametrize('control', ['<form action="/account"></form>',
                                    '<form><input type="text"></form>',
                                    '<form><button>Next</button></form>'])
async def test_active_forms_differ_from_omitted_static_content(control):
    static = f'<p>{PUBLIC} {BODY}</p>'
    stopped(await read(control + static))
    retained(await read(f'<form>{PRIVATE}</form><noscript>{PRIVATE}</noscript>' + static),
             PUBLIC, BODY)
    stopped(await read('<noscript>Fallback</noscript>' + static + SCHEMA), 'requires_js')


@pytest.mark.parametrize('field', ['hasPart', 'mainEntity', 'https://schema.org/hasPart'])
@pytest.mark.parametrize('kind', ['inline', 'object', 'string', 'cycle', 'wrapped'])
async def test_local_graph_identity_is_not_a_recommendation(field, kind):
    token = '_:component'
    claim = {'@id': token, 'isAccessibleForFree': False}
    story = {'@type': 'NewsArticle', 'url': PAGE, 'articleBody': PRIVATE + BODY}
    if kind == 'inline':
        story[field] = claim
        data = story
    else:
        ref = token if kind == 'string' else {'@id': token}
        story[field] = {'@set': [ref]} if kind == 'wrapped' else ref
        if kind == 'cycle':
            story[field] = {'@id': '_:gallery'}
            claim['hasPart'] = {'@id': '_:gallery'}
        album = {'@id': '_:gallery', 'hasPart': {'@id': token}}
        data = {'@graph': [story, album, claim]}
    stopped(await read(script(data) + RESTRICTED))
    stopped(await read(script(data)))


@pytest.mark.parametrize('edge', ['relatedLink', 'mentions', 'about'])
async def test_graph_ids_are_distinct_from_page_fragments_and_unowned_links(edge):
    protected = {'@id': '_:edition', 'isAccessibleForFree': False}
    page = {'@type': 'WebPage', 'url': PAGE, edge: {'@id': '_:edition'},
            'hasPart': {'@id': '#_:edition'}}
    retained(await read(script({'@graph': [page, protected]}) + VISIBLE), PUBLIC, BODY)
    page['hasPart'] = {'@id': '_:edition'}
    stopped(await read(script({'@graph': [page, protected]}) + VISIBLE))


async def test_blank_reference_alone_cannot_publish_a_story():
    story = {'@id': '_:edition', '@type': 'NewsArticle', 'isAccessibleForFree': True,
             'articleBody': PRIVATE + BODY}
    stopped(await read('<div role="alert">Notice</div>' + script(story)))
    story['url'] = PAGE
    story['articleBody'] = PUBLIC + BODY
    retained(await read(script(story)), PUBLIC, BODY)
    story['url'] = '/elsewhere'
    story['articleBody'] = PRIVATE + BODY
    story['isAccessibleForFree'] = False
    retained(await read(script(story) + VISIBLE), PUBLIC, BODY)
