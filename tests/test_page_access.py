"""Page scope, independent access controls and the actual offline delivery path."""
import pytest

from botmenagerie import public_links as links, runtime
from link_fixtures import USER, answer, direct_answer, make_service, selection
from test_page_boundary import BODY, PAGE, extract, script
from test_public_links import Response, Session


pytestmark = pytest.mark.asyncio
PRIVATE = 'RESTRICTED_SYNTHETIC_BODY'
OPEN = 'The “Enable JavaScript” label is a translation exercise.'
VISIBLE = f'<article><p>{OPEN}</p><p>{BODY}</p></article>'
SECRET = f'<main><p>{PRIVATE}{BODY}</p></main>'
SCHEMA = script({'@type': 'Article', 'url': PAGE, 'articleBody': PRIVATE + BODY})


def html_response(html):
    return Response(headers={'Content-Type': 'text/html'}, body=html.encode())


@pytest.mark.parametrize('markup, sentence', [
    ('不需要<strong>登入</strong>，所有人皆可閱讀。', '不需要登入，所有人皆可閱讀。'),
    ('無須<span>啟用 Java</span>Script。', '無須啟用 JavaScript。'),
    ('教學範例「<b>請先</b><i>登入</i>」請保留。', '教學範例「請先登入」請保留。'),
    ('This chapter explains “<span>Subscribe to continue</span>”.',
     'This chapter explains “Subscribe to continue”.'),
    ('JavaScript is <em>required</em> is a phrase in the exercise.',
     'JavaScript is required is a phrase in the exercise.'),
    ('程式印出<code>Enable JavaScript</code>。', '程式印出Enable JavaScript。'),
])
@pytest.mark.parametrize('container', ['article', 'main', 'div class="entry-content"', 'section'])
async def test_complete_words_across_formatting(markup, sentence, container):
    page = f'<{container}><p>{markup}</p><p>{BODY}</p><p>{markup}</p></{container.split()[0]}>'
    result = await extract(page)
    assert result.status == 'html' and result.text == ' '.join((sentence, BODY, sentence))


@pytest.mark.parametrize('tag', ['pre', 'code', 'q', 'blockquote'])
@pytest.mark.parametrize('label', ['請先登入', 'Subscribe to continue reading', 'Enable JavaScript'])
async def test_literal_in_article_and_same_control_outside(tag, label):
    page = f'<article><{tag}>{label}</{tag}><p>{BODY}</p></article>'
    result = await extract(page)
    assert result.status == 'html' and label in result.text and BODY in result.text
    gated = await extract(page + f'<p>{label}</p>')
    assert gated.status == 'access_denied'
    assert not gated.text


@pytest.mark.parametrize('label', ['請先登入', 'Subscribe to continue', 'Enable JavaScript'])
async def test_title_and_structured_prose_are_not_controls(label):
    headline = f'How to translate “{label}”'
    body = f'{label} is the phrase used in this lesson. {BODY}'
    node = script({'@type': 'NewsArticle', 'url': PAGE, 'articleBody': body})
    # A title alone cannot distinguish a lesson from an interstitial.
    published = script({'@type': 'NewsArticle', 'url': PAGE, 'articleBody': body,
                        'isAccessibleForFree': True})
    for title in (headline, label):
        prefix = f'<title>{title}</title>'
        blocked = await extract(prefix + node)
        assert blocked.status == 'access_denied' and not blocked.text and not blocked.source
        assert not links.link_report((blocked,))[1]
        result = await extract(prefix + published)
        assert result.source == 'json-ld' and title in result.text and body in result.text


@pytest.mark.parametrize('gate', [
    '<button>Sign in</button>', '<div role="dialog">Please <b>log</b> in to read</div>',
    '<main>請<strong>先</strong>登<span>入</span>。</main>',
    '<p>Subscribe <b>to</b> continue reading</p>',
    '<section role="main" class="subscriber-only"></section>',
    '<div itemprop="isAccessibleForFree">false</div>',
    '<meta name="isAccessibleForFree" content="false">',
    '<meta itemprop="isAccessibleForFree" content="true">'
    '<meta itemprop="isAccessibleForFree" content="FALSE">',
    '<article hidden class="members-only"></article>',
    '<section id="article-paywall-wrapper"></section>',
    'Other <span role="button">Sign in</span> material.',
    'Other <a role="button" href="/login">Sign in</a> material.',
    '<form><input type="Password"></form>',
    '請先登入<aside>Continue</aside>其他文字',
    '其他文字<aside>Continue</aside>請先登入',
    '<a href="/login" role="button">Sign in</a>',
    '<a href="/pay">Subscribe to read</a>',
    '<p>Please <a href="/login">sign in</a> to continue.</p>',
    script({'@type': 'Article', 'url': PAGE, '@id': '/different', 'isAccessibleForFree': False}),
    script({'@type': 'Article', 'mainEntityOfPage': {'@id': '/different', 'url': PAGE},
            'isAccessibleForFree': False}),
    script({'@type': 'WebPage', 'url': PAGE, 'hasPart': {'isAccessibleForFree': False}}),
    script({'@type': 'WebPage', 'url': PAGE,
            'mainEntity': {'@type': 'Article', 'url': PAGE, 'isAccessibleForFree': False}}),
    script({'@graph': [{'@type': ['Thing', 'https://schema.org/WebPage'], '@id': PAGE + '#page',
                         'hasPart': [{'isAccessibleForFree': False}]}]}),
])
@pytest.mark.parametrize('after', [False, True])
async def test_independent_control_beats_visible_and_structured_text(gate, after):
    content = SCHEMA + SECRET + f'<article>{BODY * 6}</article>'
    result = await extract(content + gate if after else gate + content)
    assert result.status == 'access_denied' and not result.text and not result.source
    report, readable = links.link_report((result,))
    assert not readable and PRIVATE not in report and BODY not in report


@pytest.mark.parametrize('gate, alone, alongside', [
    ('<noscript><p>JavaScript is <b>required</b></p></noscript>', 'requires_js', 'requires_js'),
    ('<section>Enable <span>Java</span>Script to read</section>', 'metadata_only', 'access_denied'),
    ('<div role="alert">請啟用 JavaScript</div>', 'access_denied', 'access_denied'),
])
async def test_script_barrier_and_static_fallback(gate, alone, alongside):
    for doc in (gate, gate + SCHEMA, SECRET + gate, SCHEMA + SECRET + gate):
        result = await extract(doc)
        assert result.status == (alone if doc == gate else alongside) and not result.text
        assert not links.link_report((result,))[1]
    fallback = await extract('<noscript>Supplemental text.</noscript>' + VISIBLE)
    assert fallback.status == 'html' and OPEN in fallback.text and 'Supplemental text' not in fallback.text


@pytest.mark.parametrize('other', [
    '<a href="/login">Sign in</a>',
    '<div><a href="/login"><b>登入</b></a></div>',
    '<nav><button>Sign in</button></nav>',
    '<aside class="recommendations"><article class="paywall">Other.</article></aside>',
    '<div hidden><button>Sign in</button></div>',
    '<span aria-hidden="true">Subscribe to read</span>',
    '<aside><p>請先登入</p><article class="subscriber-only">Other.</article></aside>',
    script({'@type': 'WebPage', 'url': PAGE + '?another=1', 'isAccessibleForFree': False}),
    script({'@type': 'Article', 'mainEntityOfPage': {'@id': '/different', 'url': '/different'},
            'isAccessibleForFree': False}),
    script({'@type': 'Article', '@id': '/other#story', 'articleBody': PRIVATE + BODY,
            'isAccessibleForFree': False}),
    script({'@type': 'WebPage', 'url': PAGE,
            'relatedLink': {'@type': 'Article', 'isAccessibleForFree': False}}),
])
async def test_navigation_and_other_documents_are_out_of_scope(other):
    result = await extract(other + VISIBLE)
    assert result.status == 'html' and OPEN in result.text and BODY in result.text
    assert PRIVATE not in result.text


@pytest.mark.parametrize('container', ['main', 'div role="main"'])
async def test_unclosed_primary_alone_is_not_a_gate(container):
    node = script({'@type': 'Article', 'url': PAGE, 'articleBody': BODY})
    page = f'<body>{node}<{container}>'
    for prefix in ('This is a public lesson. ', '請先登入'):
        blocked = await extract(page + prefix + BODY + '</body>')
        assert blocked.status == 'access_denied' and not blocked.text and not blocked.source
        assert not links.link_report((blocked,))[1]
        closed = await extract(page + f'<article><p>{prefix}{BODY}</p></article></{container.split()[0]}></body>')
        assert closed.source == 'json-ld' and BODY in closed.text
        visible = await extract(f'<{container}><p>{prefix}{BODY}</p>')
        assert visible.status == 'html' and BODY in visible.text and prefix in visible.text


@pytest.mark.parametrize('kind, expected', [('403', 'access_denied'), ('current', 'access_denied'),
                                            ('unrelated', 'html')])
async def test_redirect_final_identity_and_access(kind, expected):
    url = 'https://example.org/final'
    meta = script({'@type': 'WebPage', 'url': PAGE if kind == 'unrelated' else url,
                   'isAccessibleForFree': False})
    final = html_response(meta + VISIBLE)
    if kind == '403':
        final = Response(403, {'Content-Type': 'text/html'}, SECRET.encode())
    session = Session([Response(302, {'Location': '/final'}), final])
    item, = await links.read_public_links((PAGE,), session_factory=lambda: session)
    assert [target for target, _ in session.calls] == [PAGE, url]
    assert item.status == expected and (OPEN in item.text if expected == 'html' else not item.text)
    assert PRIVATE not in item.text


class Batch:
    def __init__(self, kind, mixed, layered=False):
        self.urls = (PAGE,) + (('https://example.net/other',) if mixed else ())
        notice = {'access_denied': '<p>Subscribe to continue reading</p>',
                  'requires_js': '<noscript>Enable JavaScript</noscript>'}[kind]
        content = SCHEMA + SECRET + notice
        if layered and kind == 'access_denied':
            content = SCHEMA + SECRET + script({'@graph': [
                {'@type': 'WebPage', 'url': PAGE, 'hasPart': {'@id': '#private'}},
                {'@id': '#private', 'https://schema.org/isAccessibleForFree': False},
            ]})
        elif layered:
            content = SCHEMA + '<main>Loading…</main><noscript>Use the app.</noscript>'
        self.session = Session([html_response(content)]
                               + ([html_response(VISIBLE)] if mixed else []))
        self.results = ()

    async def read(self, urls):
        assert urls == self.urls and not self.results
        self.results = await links.read_public_links(urls, session_factory=lambda: self.session)
        return self.results

    def check(self, kind, mixed, sent, reply, history, meter, logs):
        assert len(self.results) == len(self.session.calls) == len(self.urls)
        assert self.results[0].status == kind and not self.results[0].text
        report, ok = links.link_report(self.results)
        assert ok == mixed and (OPEN in report) == mixed
        assert (OPEN in str(sent)) == mixed and OPEN not in str(sent[:-1])
        assert not history and kind in report
        assert any(links.link_status_summary(self.results, locale=locale) in reply for locale in ('zh-TW', 'en'))
        assert PRIVATE not in str((report, reply, sent, history, meter['csv'].decode(), logs))
        assert PAGE not in str(sent)


@pytest.mark.parametrize('layered', [False, True])
@pytest.mark.parametrize('kind', ['access_denied', 'requires_js'])
@pytest.mark.parametrize('auto', [False, True])
@pytest.mark.parametrize('mixed', [False, True])
async def test_page_on_wire(config_factory, monkeypatch, caplog, kind, auto, mixed, layered):
    batch = Batch(kind, mixed, layered)
    replies = (selection(tuple(range(1, len(batch.urls) + 1))), answer()) if auto else (direct_answer(),)
    service, sent = make_service(config_factory, *replies)
    monkeypatch.setattr(runtime, 'read_public_links', batch.read)
    caplog.set_level('INFO')
    try:
        reply = await service.ask(**USER, question='Read ' + ' '.join(batch.urls),
                                  auto_links=auto, read_links=not auto)
        meter = service.usage_meter.report(export=True)
        assert len(sent) == meter['calls'] == int(auto) + int(mixed)
        assert meter['questions'] == 1 and service.quota.counts(USER['user_id']) == (1, 1)
        if mixed:
            assert 'tools' not in sent[-1] and OPEN in sent[-1]['messages'][-1]['content']
        batch.check(kind, mixed, sent, reply.text, service.history.items, meter, caplog.text)
    finally:
        await service.close()


@pytest.mark.parametrize('revoke', [False, True])
async def test_access_before_read_and_on_redirect(config_factory, monkeypatch, revoke):
    session = Session([Response(302, {'Location': '/next'}), html_response(SECRET)])
    service, sent = make_service(config_factory)
    allowed = True

    async def local(urls):
        def redirect(url, **kwargs):
            nonlocal allowed
            allowed = False
            return Session.get(session, url, **kwargs)

        session.get = redirect
        return await links.read_public_links(urls, session_factory=lambda: session)

    monkeypatch.setattr(runtime, 'read_public_links', local)
    try:
        with pytest.raises(runtime.AccessError):
            await service.ask(**USER, question=PAGE, read_links=True,
                              access_check=lambda: revoke and allowed)
        assert not sent and not service.history.items
        assert len(session.calls) == int(revoke)
        if not revoke:
            assert service.quota.counts(USER['user_id']) == (0, 0) and not service._last
            assert service.usage_meter.report()['calls'] == 0
    finally:
        await service.close()


@pytest.mark.parametrize('gate', [
    '<article itemscope itemtype="https://schema.org/Article"><header>'
    '<meta itemprop="isAccessibleForFree" content="false"></header></article>',
    '<meta itemprop="https://schema.org/isAccessibleForFree" content="false">',
    '<header><div role="dialog">Subscribe<br>to continue</div></header>',
    '<div role="dialog">Subscribe<br>to continue</div>',
    '<section itemscope itemtype="https://schema.org/Article" itemid="#story">'
    '<meta itemprop="isAccessibleForFree" content="false"></section>',
    script({'@type': 'ReportageNewsArticle', 'url': PAGE, 'isAccessibleForFree': False}),
    script({'@type': 'Report', '@id': PAGE, 'isAccessibleForFree': False}),
    script({'@type': 'WebPage', 'url': PAGE, 'hasPart': {'@id': '#paid'}})
    + script({'@id': PAGE + '#paid', 'isAccessibleForFree': False}),
])
async def test_disclosure_before_selection(gate):
    result = await extract(SCHEMA + SECRET + gate)
    assert result.status == 'access_denied' and not result.text and not result.source


@pytest.mark.parametrize('reverse', [False, True])
@pytest.mark.parametrize('linked', [False, True])
async def test_disclosure_graph_scope_and_cycle(reverse, linked):
    graph = [
        {'@type': 'Article', 'url': PAGE, '@id': '#story',
         'hasPart' if linked else 'relatedLink': [{'@id': '#wall'}]},
        {'@type': 'WebPageElement', '@id': PAGE + '#wall', 'hasPart': {'@id': '#story'}},
        {'@id': '#wall', 'isAccessibleForFree': False},
    ]
    result = await extract(script({'@graph': graph[::-1] if reverse else graph}) + VISIBLE)
    assert result.status == ('access_denied' if linked else 'html')
    assert (not result.text) if linked else (OPEN in result.text and BODY in result.text)


@pytest.mark.parametrize('other', [
    '<aside class="recommendations subscriber-only">Other item</aside>',
    '<section itemscope itemtype="https://schema.org/Article" itemid="/other">'
    '<meta itemprop="isAccessibleForFree" content="false">'
    f'<a itemprop="url" href="/other">{PRIVATE}</a><p>{PRIVATE * 40}</p></section>',
    script({'@type': 'ReportageNewsArticle', 'url': '/other', 'isAccessibleForFree': False}),
])
async def test_disclosure_elsewhere_cannot_hide_or_supply_the_article(other):
    result = await extract(other + VISIBLE)
    assert result.status == 'html' and OPEN in result.text and PRIVATE not in result.text


@pytest.mark.parametrize('first, last', [('不需要', '登入'), ('無須', '啟用 JavaScript'),
                                        ('No need to', 'sign in')])
async def test_disclosure_line_break_preserves_sentence(first, last):
    result = await extract(f'<article><p>{first}<br>{last}</p><p>{BODY}</p></article>')
    assert result.status == 'html' and BODY in result.text
    assert result.text.replace(' ', '').startswith((first + last).replace(' ', ''))


@pytest.mark.parametrize('notice', [
    '<noscript>Enable<br>JavaScript to read</noscript>',
    '<noscript>Please enable JavaScript to view this site.</noscript>',
])
async def test_disclosure_script_fallback_without_static_article(notice):
    result = await extract(notice + SCHEMA)
    assert result.status == 'requires_js' and not result.text


@pytest.mark.parametrize('gate', [
    '<data itemprop="isAccessibleForFree" value="false"></data>',
    '<div itemprop="schema:isAccessibleForFree"><span>false</span></div>',
    script({'@type': 'ReportageNewsArticle', 'mainEntityOfPage': {'@id': PAGE},
            'isAccessibleForFree': False}),
    script({'@type': 'Report', 'mainEntityOfPage': {'@id': '/elsewhere', 'url': PAGE},
            'isAccessibleForFree': False}),
    script({'@type': 'Article', 'url': PAGE, 'https://schema.org/isAccessibleForFree': False}),
    script({'@type': 'Article', 'url': PAGE, 'isAccessibleForFree': True,
            'schema:hasPart': {'http://schema.org/isAccessibleForFree': False}}),
    script({'@type': 'Article', 'url': PAGE, 'isAccessibleForFree': True,
            'schema:isAccessibleForFree': False}),
    script({'@type': 'Article', 'url': PAGE, 'hasPart': [{'@id': '#reserved'}]})
    + script({'@id': '#reserved', 'isAccessibleForFree': {'@value': False}}),
])
async def test_scoped_declaration_alternate_form(gate):
    blocked = await extract(gate + SECRET + SCHEMA)
    assert blocked.status == 'access_denied' and not blocked.text and not blocked.source


@pytest.mark.parametrize('marker', [
    '<data itemprop="isAccessibleForFree" value="true"></data>',
    script({'@type': 'Article', 'url': PAGE, 'isAccessibleForFree': {'@value': True}}),
    script({'@type': 'Report', 'mainEntityOfPage': {'@id': '/other'},
            'isAccessibleForFree': False}),
    script({'@type': 'WebPage', 'url': PAGE,
            'schema:relatedLink': {'isAccessibleForFree': False}}),
])
async def test_scoped_declaration_public_control(marker):
    public = await extract(marker + VISIBLE)
    assert public.status == 'html' and BODY in public.text and OPEN in public.text


@pytest.mark.parametrize('placeholder', ['<main>Loading…</main>', '<h1>News</h1>'])
async def test_scoped_declaration_placeholder_cannot_replace_static_article(placeholder):
    notice = '<noscript>Please enable JavaScript to view this site.</noscript>'
    result = await extract(placeholder + notice + SCHEMA)
    assert result.status == 'requires_js' and not result.text


async def test_fallback_with_real_static_text_uses_visible_body_only():
    result = await extract('<noscript>Supplemental text.</noscript>' + VISIBLE + SCHEMA)
    assert result.status == 'html' and OPEN in result.text and BODY in result.text
    assert PRIVATE not in result.text and 'Supplemental text.' not in result.text
