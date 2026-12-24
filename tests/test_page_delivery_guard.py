"""Offline delivery from HTTP responses through the metered provider and back."""
import pytest

from botmenagerie import public_links as links, runtime
from link_fixtures import USER, answer, direct_answer, make_service, selection
from test_link_extraction import BODY, script
from test_public_links import Response, Session


pytestmark = pytest.mark.asyncio
ORIGIN = 'https://example.org/lesson-entry'
FINAL = 'https://example.org/lesson'
OTHER = 'https://example.net/aside-reference'
OMITTED = 'https://example.com/unused-page'
HIDDEN = 'WITHHELD-SCHEMA-641'
OPEN = 'VISIBLE-LESSON-827'
PRIOR = 'PREVIOUS-CHAT-954'
SUMMARY = 'LESSON-REPLY-832'
LESSON = (
    '<header><button>Sign <b>in</b></button></header><article>'
    f'<p>{OPEN} {BODY}</p><table><tr><td>Lo<span>gin</span></td>'
    '<td>登<strong>入</strong></td></tr></table>'
    '<blockquote>教材例句：「請先<span>登入</span>才能閱讀全文。」</blockquote></article>'
)
QUESTION = f'Compare the first two sources. {ORIGIN} {OTHER} {OMITTED}'


def declaration(url):
    return script({'@type': 'Article', 'url': url, 'isAccessibleForFree': False,
                   'articleBody': HIDDEN + BODY})


def behind_notice(notice, url):
    return notice + script({'@type': 'Article', 'url': url, 'articleBody': HIDDEN + BODY})


class Pages:
    """Use the production reader, substituting only the HTTP responses."""

    def __init__(self, *documents, redirect=False):
        responses = [Response(headers={'Content-Type': 'text/html'}, body=doc.encode()) for doc in documents]
        if redirect:
            responses.insert(0, Response(302, {'Location': '/lesson'}))
        self.transport = Session(responses)
        self.results = ()

    async def read(self, urls):
        assert not self.results
        self.results = await links.read_public_links(urls, session_factory=lambda: self.transport)
        return self.results

    def received(self, *urls):
        assert [url for url, _ in self.transport.calls] == list(urls)
        assert not self.transport.responses
        assert self.results and all(result.bytes_read > 0 for result in self.results)


def check_private(pages, sent, reply, history, meter, logs, indices=None):
    report, readable = links.link_report(pages.results, indices=indices)
    assert readable == any(result.text for result in pages.results)
    assert HIDDEN not in str(sent)
    assert any(links.link_status_summary(pages.results, locale=lang, indices=indices) in reply
               for lang in ('zh-TW', 'en'))
    assert HIDDEN not in str(([item.text for item in pages.results], report, reply))
    assert PRIOR not in str(sent)
    for value in (OPEN, HIDDEN, SUMMARY, ORIGIN, FINAL, OTHER, OMITTED):
        assert value not in str((history, meter['csv'].decode(), logs))
    for url in (ORIGIN, FINAL, OTHER, OMITTED):
        assert url not in str((sent, reply))
    return report


def check_redirect(pages, same_page, sent, reply, history, meter, logs):
    pages.received(ORIGIN, FINAL)
    item, = pages.results
    report = check_private(pages, sent, reply, history, meter, logs)
    if same_page:
        assert item.status == 'access_denied' and not item.text and not item.source
        assert not sent and OPEN not in report + reply
    else:
        assert item.status == 'html' and len(sent) == 1
        for phrase in (OPEN, 'Login', '登入', '請先登入才能閱讀全文。'):
            assert phrase in item.text and phrase in report and phrase in str(sent[0])


NOTICES = (
    '<main><p><span role="alert">Brief <b>notice</b> only.</span></p></main>',
    '<main><p>Another <i>notice</i>.</p></main>',
    '<div role="dialog">請先<span>登入</span>才能閱讀全文。</div>',
    '<p>Abonnez-<strong>vous</strong> pour lire la suite.</p>',
    '<div role="alert">Please enable <i>Java</i>Script to view this page.</div>',
)


def check_stopped(pages, sent, reply, history, meter, logs):
    pages.received(ORIGIN)
    item, = pages.results
    check_private(pages, sent, reply, history, meter, logs)
    assert not item.text and not item.source and not sent
    assert item.status not in ('html', 'text', 'requires_js')


def selected():
    return Pages(behind_notice(NOTICES[0], OTHER), LESSON + declaration(OMITTED))


def check_selection(pages, sent, reply, history, meter, logs):
    pages.received(OTHER, ORIGIN)
    closed, lesson = pages.results
    report = check_private(pages, sent, reply, history, meter, logs, indices=(2, 1))
    assert not closed.text and closed.status not in ('html', 'text', 'requires_js')
    assert lesson.status == 'html' and OPEN in lesson.text
    assert report.index('Link 2: access_denied.') < report.index('Link 1: html.')
    assert (closed.host, lesson.host) == ('example.net', 'example.org')
    selection, final = sent
    assert [tool['function']['name'] for tool in selection['tools']] == ['read_public_links']
    assert OPEN not in str(selection) and 'tools' not in final
    tool = final['messages'][-1]
    assert tool['role'] == 'tool' and OPEN in tool['content'] and 'Login' in tool['content']
    assert SUMMARY in reply and '3. example.com' not in reply


def check_next(request):
    assert PRIOR in str(request)
    for value in (HIDDEN, OPEN, SUMMARY, 'aside-reference', 'lesson-entry'):
        assert value not in str(request)


def counts(service, sent, questions, calls):
    meter = service.usage_meter.report(export=True)
    assert len(sent) == meter['calls'] == calls
    assert meter['questions'] == questions
    assert service.quota.counts(USER['user_id']) == (questions, questions)
    return meter


@pytest.mark.parametrize('same_page', [True, False])
async def test_redirect_changes_which_declaration_governs_delivery(config_factory, monkeypatch, caplog, same_page):
    pages = Pages(LESSON + declaration(FINAL if same_page else OTHER), redirect=True)
    service, sent = make_service(config_factory, direct_answer())
    monkeypatch.setattr(runtime, 'read_public_links', pages.read)
    caplog.set_level('INFO')
    try:
        reply = await service.ask(**USER, question='Read ' + ORIGIN, read_links=True)
        meter = counts(service, sent, 1, int(not same_page))
        check_redirect(pages, same_page, sent, reply.text, service.history.items, meter, caplog.text)
        assert not service.history.items
        if not same_page:
            assert 'tools' not in sent[0] and 'Mock answer' in reply.text
    finally:
        await service.close()


@pytest.mark.parametrize('notice', NOTICES)
async def test_split_notice_never_submits_the_hidden_article(config_factory, monkeypatch, caplog, notice):
    pages = Pages(behind_notice(notice, ORIGIN))
    service, sent = make_service(config_factory, direct_answer())
    monkeypatch.setattr(runtime, 'read_public_links', pages.read)
    caplog.set_level('INFO')
    try:
        reply = await service.ask(**USER, question='Read ' + ORIGIN, read_links=True)
        check_stopped(pages, sent, reply.text, service.history.items,
                      service.usage_meter.report(export=True), caplog.text)
        counts(service, sent, 1, 0)
        assert not service.history.items
    finally:
        await service.close()


async def test_selected_order_and_ordinary_chat_after_mixed_results(config_factory, monkeypatch, caplog):
    pages = selected()
    service, sent = make_service(config_factory, selection((2, 1)), answer(SUMMARY), answer(),
                                 user_daily_limit=2, group_daily_limit=2)
    monkeypatch.setattr(runtime, 'read_public_links', pages.read)
    key = (USER['guild_id'], USER['channel_id'], USER['user_id'], USER['private'])
    service.history.add(key, PRIOR, 'Earlier reply')
    caplog.set_level('INFO')
    try:
        reply = await service.ask(**USER, question=QUESTION, auto_links=True)
        meter = counts(service, sent, 1, 2)
        check_selection(pages, sent, reply.text, service.history.items, meter, caplog.text)
        assert len(service.history.get(key)) == 2
        await service.ask(**USER, question='Continue the conversation', web='off')
        counts(service, sent, 2, 3)
        check_next(sent[2])
    finally:
        await service.close()


@pytest.mark.parametrize('revoke', [True, False])
async def test_public_schema_rechecks_access_after_body_arrives(config_factory, monkeypatch, caplog, revoke):
    pages = Pages(script({'@type': 'Article', 'url': ORIGIN, 'isAccessibleForFree': True,
                          'articleBody': OPEN + BODY}))
    service, sent = make_service(config_factory, direct_answer())
    monkeypatch.setattr(runtime, 'read_public_links', pages.read)
    caplog.set_level('INFO')
    try:
        turn = service.ask(**USER, question='Read ' + ORIGIN, read_links=True,
                           access_check=lambda: not (revoke and pages.results))
        if revoke:
            with pytest.raises(runtime.AccessError):
                await turn
            assert not sent
        else:
            assert 'Mock answer' in (await turn).text
            assert OPEN in sent[0]['messages'][-1]['content']
        pages.received(ORIGIN)
        item, = pages.results
        assert item.source == 'json-ld' and OPEN in item.text
        counts(service, sent, 1, int(not revoke))
        assert not service.history.items and OPEN not in caplog.text
    finally:
        await service.close()
