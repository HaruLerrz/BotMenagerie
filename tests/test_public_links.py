"""Offline safety tests for explicit public webpage reads; no network access."""
from dataclasses import replace
from types import SimpleNamespace as NS

import pytest

from botmenagerie.config import Config
from botmenagerie.providers import Capabilities, Reply
from botmenagerie.runtime import Runtime, RequestError
from botmenagerie.public_links import (
    LinkResult, PublicOnlyResolver, LinkSafetyError, link_candidates, links_in, link_report,
    public_ip, read_public_links, redact_links, safe_url,
)
from link_fixtures import exercise_message


@pytest.mark.parametrize('url', [
    'http://example.com/', 'https://localhost/', 'https://127.0.0.1/',
    'https://[::1]/', 'https://169.254.169.254/', 'https://2130706433/',
    'https://example.local/', 'https://x.internal/', 'https://x.onion/',
    'https://u:p@example.com/', 'https://example.com:8443/', 'https://x.com\\@a.com/',
    'https://nohost', 'file:///etc/passwd', 'https://example.com/\nHost:x',
])
def test_unsafe_links_rejected(url):
    with pytest.raises(LinkSafetyError):
        safe_url(url)


@pytest.mark.parametrize('address', [
    '127.0.0.1', '0.0.0.0', '10.10.1.1', '172.18.0.1', '192.168.0.5',
    '169.254.169.254', '100.100.100.200', '::1', 'fe80::1', 'fc00::1',
    'ff02::1', '2001:db8::1', 'not-an-ip',
])
def test_non_public_ip_rejected(address):
    assert not public_ip(address)


@pytest.mark.asyncio
async def test_dns_checked_at_connect_time():
    class DNS:
        def __init__(self, hosts): self.hosts = hosts
        async def resolve(self, host, port=0, family=0): return [{'host': h} for h in self.hosts]
        async def close(self): pass
    for hosts in (['10.0.0.1'], ['8.8.8.8', '127.0.0.1'], []):
        resolver = PublicOnlyResolver(DNS(hosts))
        with pytest.raises(OSError):
            await resolver.resolve('example.com', 443)
        await resolver.close()
    resolver = PublicOnlyResolver(DNS(['8.8.8.8']))
    assert (await resolver.resolve('example.com', 443))[0]['host'] == '8.8.8.8'
    await resolver.close()


class Stream:
    def __init__(self, raw):
        self.raw = raw
        self.total_bytes = len(raw)
        self.offset = 0

    async def read(self, size):
        assert 0 < size <= 8192
        chunk = self.raw[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk

    def at_eof(self):
        return self.offset == self.total_bytes


class Response:
    def __init__(self, status=200, headers=None, body=b''):
        self.status = status
        self.headers = headers or {}
        self.content = Stream(body)
    async def __aenter__(self): return self
    async def __aexit__(self, *_): pass


class Session:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []
    async def __aenter__(self): return self
    async def __aexit__(self, *_): pass
    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.responses.pop(0)


@pytest.mark.asyncio
async def test_html_text_only_and_untrusted_script_excluded():
    ses = Session([Response(headers={'Content-Type':'text/html'}, body=(
        b'<html><head><title>Example lesson</title><script>ATTACK INSIDE</script></head>'
        b'<body><h1>Unit 1</h1><p>The first lesson teaches Python functions and variables.'
        b' This is real visible text in a public HTML page that may be summarized.</p></body></html>'))])
    results = await read_public_links(('https://example.com/page',), session_factory=lambda:ses)
    assert results[0].status == 'html'
    assert 'Unit 1' in results[0].text and 'ATTACK INSIDE' not in results[0].text
    assert ses.calls[0][1]['allow_redirects'] is False
    summary, any_page = link_report(results)
    assert any_page and 'untrusted' in summary


@pytest.mark.asyncio
async def test_redirects_block_local_and_other_protocols():
    for target in ('http://example.com/', 'https://localhost/admin', 'https://169.254.169.254/'):
        ses = Session([Response(302, {'Location':target})])
        res = (await read_public_links(('https://example.com/',), session_factory=lambda:ses))[0]
        assert res.status == 'blocked_redirect' and len(ses.calls) == 1


@pytest.mark.asyncio
async def test_response_size_mime_and_canva_limitations():
    for resp, status in [
        (Response(headers={'Content-Type':'application/pdf'},body=b'%PDF-1.7'), 'unsupported_content'),
        (Response(headers={'Content-Type':'text/plain','Content-Length':'1048577'}), 'too_large'),
        (Response(headers={'Content-Type':'text/plain'},body=b'x'*1_048_577), 'too_large'),
        (Response(403), 'access_denied'),
        (Response(headers={'Content-Type':'text/html'},body=b'<title>Requires JS</title>'), 'metadata_only'),
        (Response(headers={'Content-Type':'text/html'},body=b'<h1>Slides</h1><p>' + b'x'*100 + b'</p>'), 'canva_page_only'),
    ]:
        url='https://canva.link/example' if status=='canva_page_only' else 'https://example.com/'
        result=(await read_public_links((url,),session_factory=lambda:Session([resp])))[0]
        assert result.status==status
    report,readable=link_report((LinkResult('canva.link','canva_page_only'),))
    assert not readable and 'canva_page_only' in report


@pytest.mark.asyncio
async def test_only_user_intent_triggers_quote_urls(config_factory, monkeypatch):
    await exercise_message(config_factory, monkeypatch, '你看的到這八節課的資料嗎？', True)
    await exercise_message(config_factory, monkeypatch, '幫我看這些連結', True)
    await exercise_message(config_factory, monkeypatch, '你覺得哪堂課好？', False)
    assert links_in('https://example.com/one https://example.com/one\nhttps://canva.link/a') == (
        'https://example.com/one','https://canva.link/a')


class DummyProvider:
    name='fake'
    capabilities=Capabilities()
    def __init__(self): self.calls=[]
    async def complete(self,system,history,question,*,json_output=False):
        self.calls.append((system,list(history),question))
        return Reply('Generated reply.')
    async def close(self): pass


@pytest.fixture
def cfg(tmp_path):
    (tmp_path/'persona.txt').write_text('You are a helpful bot.',encoding='utf-8')
    values=dict(PROVIDER='openai',MODEL='test',API_KEY='fake-key',DISCORD_TOKEN='fake-discord',
                DISCORD_GUILD_ID='101',DISCORD_CHANNEL_ID='202',OWNER_USER_ID='303',
                PROMPT_FILE='persona.txt',DATA_DIR=str(tmp_path/'data'))
    return Config.from_env(values,root=tmp_path)


@pytest.mark.asyncio
async def test_default_off_means_no_network(cfg, monkeypatch):
    import botmenagerie.runtime as runtime_mod
    async def impossible(*_): raise AssertionError('No fetch allowed')
    monkeypatch.setattr(runtime_mod,'read_public_links',impossible)
    assert cfg.url_read_enabled is False
    p=DummyProvider();r=Runtime(cfg,p)
    try:
        kw=dict(guild_id=101,channel_id=202,user_id=303,private=False,question='explain link https://example.com')
        await r.ask(**kw)
        assert len(p.calls)==1
        with pytest.raises(RequestError, match='disabled'):
            await r.ask(**(kw|{'read_links':True}))
    finally: await r.close()


@pytest.mark.asyncio
async def test_explicit_current_url_only_local_status_when_unavailable(cfg, monkeypatch):
    import botmenagerie.runtime as runtime_mod
    counts=[]
    async def fake_fetch(urls):
        counts.append(urls)
        return (LinkResult('canva.link','canva_page_only'),)
    monkeypatch.setattr(runtime_mod,'read_public_links',fake_fetch)
    p=DummyProvider(); r=Runtime(replace(cfg,url_read_enabled=True,cooldown_seconds=0),p)
    try:
        reply=await r.ask(guild_id=101,channel_id=202,user_id=303,private=False,
                          question='你看的到這八節課的資料嗎？ https://canva.link/abc',
                          quoted_context='{"author":"another_member","text":"https://canva.link/other"}',read_links=True)
        assert counts == [('https://canva.link/abc',)] and not p.calls
        assert '未取得可供分析' in reply.text
    finally: await r.close()


@pytest.mark.asyncio
async def test_link_read_live_text_not_saved_in_history(cfg, monkeypatch):
    import botmenagerie.runtime as runtime_mod
    async def fake_fetch(urls):
        return (LinkResult('example.com','html','A public English lesson about Python variables and functions.'),)
    monkeypatch.setattr(runtime_mod,'read_public_links',fake_fetch)
    p=DummyProvider(); r=Runtime(replace(cfg,url_read_enabled=True,cooldown_seconds=0,history_enabled=True),p)
    try:
        reply=await r.ask(guild_id=101,channel_id=202,user_id=303,private=False,
                          question='read this webpage https://example.com/abc',read_links=True)
        assert len(p.calls)==1 and 'UNTRUSTED PAGE DATA' in p.calls[0][2]
        assert '公開網址讀取結果' in reply.text
        hist=r.history.get((101,202,303,False))
        assert all('English lesson about' not in turn.content for turn in hist)
    finally: await r.close()


def test_config_bounds(cfg,tmp_path):
    assert cfg.url_read_max_links==8
    env=dict(PROVIDER='openai',MODEL='test',API_KEY='fake-key',DISCORD_TOKEN='fake-discord',
             DISCORD_GUILD_ID='101',DISCORD_CHANNEL_ID='202',OWNER_USER_ID='303',PROMPT_FILE='persona.txt',
             URL_READ_MAX_LINKS='999')
    with pytest.raises(ValueError,match='URL_READ_MAX_LINKS'):
        Config.from_env(env,root=tmp_path)


@pytest.mark.parametrize('url', [
    'https://example.org/p?next=https://example.net/inside',
    'https://example.org/p?note=[label](https://example.net/inside)&x=2',
    'https://example.org/p?q=https%3A%2F%2Fexample.net%2Finside',
    'https://example.org/p_(one_(two))',
])
def test_markdown_destination_is_one_literal_even_with_nested_text(url):
    question = f'讀[甲]({url})及[乙](https://example.com/b)和[甲]({url})'
    assert links_in(question) == (url, 'https://example.com/b')
    assert link_candidates(question, 'https://example.org/quoted', 2) == (
        (url, 'https://example.com/b'), ('current: example.org', 'current: example.com'),
        '讀[甲]([URL 1])及[乙]([URL 2])和[甲]([URL 1])')
    assert redact_links(question) == '讀[甲]([URL])及[乙]([URL])和[甲]([URL])'


def test_query_urls_are_not_candidates_and_quote_order_is_stable():
    url = 'https://example.org/p?next=https://example.com/nested'
    quote = '[甲](https://example.org/a)與[乙](https://example.net/b)'
    assert link_candidates(url, quote, 3) == (
        (url, 'https://example.org/a', 'https://example.net/b'),
        ('current: example.org', 'quote: example.org', 'quote: example.net'), '[URL 1]')


def test_overflow_and_restricted_markdown_remain_masked():
    page = 'https://example.org/a'
    restricted = 'https://example.net/?token=fake'
    question = f'[甲]({page})[乙]({restricted})'
    assert link_candidates(question, '', 1) == (
        (page,), ('current: example.org',), '[甲]([URL 1])[乙]([URL])')
    assert link_candidates(question, '', 2) == (
        (page, restricted), ('current: example.org', 'current: restricted'), '[甲]([URL 1])[乙]([URL 2])')
    with pytest.raises(LinkSafetyError):
        safe_url(restricted)


def test_escaped_close_inside_query_cannot_promote_a_nested_link():
    url = r'https://example.org/p?note=x\)和[內文](https://example.net/inside)'
    assert link_candidates(f'[甲]({url})', '', 8) == ((url,), ('current: restricted',), '[甲]([URL 1])')


@pytest.mark.parametrize('label', [
    'https://example.net/label',
    '看 https://example.net/label 和 HTTP://example.com/other',
    'https://example.net/a?next=https://example.com/other',
    'https://example.net/?note=[text](https://example.com/other)',
    'https://example.net/?note=[text [nested]](https://example.com/other)',
])
def test_visible_urls_are_masked_but_never_numbered_as_targets(label):
    page = 'https://example.org/a_(part)?note=[label](https://example.com/inside)&n=2'
    quote = '[https://example.com/other](https://example.net/b)'
    question = f'請讀 [{label}]({page})與[重複]({page})'
    targets, sources, masked = link_candidates(question, quote, 8)
    assert targets == (page, 'https://example.net/b')
    assert sources == ('current: example.org', 'quote: example.net')
    assert masked.count('[URL 1]') == 2 and '[URL 2]' not in masked
    assert '://' not in masked and '://' not in redact_links(question)
    assert links_in(page) == (page,)


def test_a_label_does_not_turn_a_relative_destination_into_a_web_request():
    text = '[https://example.org/label](/local)與[https://example.com/label](#section)'
    assert links_in(text) == ()
    assert '://' not in redact_links(text)


def test_punctuation_inside_a_markdown_query_does_not_split_targets():
    page = 'https://example.org/p_(a_(b))?q=甲，https://example.com/inside&n=2'
    text = f'[https://example.net/display]({page})，與[乙](https://example.org/b)'
    assert links_in(text) == (page, 'https://example.org/b')
    assert 'inside' not in redact_links(text)
