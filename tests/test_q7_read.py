"""Offline regression checks. Uses a fake HTTP transport and synthetic content."""
import json
import unittest
from botmenagerie import public_links as links

PAGE = 'https://example.org/story'
BODY = ('This is a synthetic sample. It is a short lesson on how to write translations '
        'of common interface messages. ')
ARTICLE = '<article><p>VISIBLE-SAMPLE ' + BODY + '</p></article>'
DATA = {'@type': 'Article', 'url': PAGE, 'articleBody': 'LD-SAMPLE ' + BODY * 4}
SCHEMA = '<script type="application/ld+json">' + json.dumps(DATA) + '</script>'


class Fixture:
    def __init__(self, html, status=200):
        self.status = status
        self.body = ('<!doctype html><html><head></head><body>' + html + '</body></html>').encode()
        self.total_bytes = len(self.body)
        self.headers = {'Content-Type': 'text/html'}
        self.calls = []
        self.content = self

    def get(self, url, **kwargs):
        self.calls.append(url)
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def iter_chunked(self, n):
        while self.body:
            yield await self.read(n)

    async def read(self, n):
        data, self.body = self.body[:n], self.body[n:]
        return data

    def at_eof(self):
        return not self.body


class TestReadingScope(unittest.IsolatedAsyncioTestCase):
    async def check_read(self, html, expected, required=(), status=200):
        session = Fixture(html, status)
        result, = await links.read_public_links((PAGE,), session_factory=lambda: session)
        self.assertEqual(session.calls, [PAGE])
        report, readable = links.link_report((result,))
        self.assertEqual((result.status, readable, 'LD-SAMPLE' in report),
                         (expected, expected == 'html', False))
        if expected != 'html':
            self.assertFalse(result.text)
            self.assertNotIn('VISIBLE-SAMPLE', report)
        else:
            for word in required:
                self.assertIn(word, result.text)
                self.assertIn(word, report)

    async def test_standalone_notices(self):
        for notice, expected in [
            ('<div role="dialog">請先登入</div>', 'access_denied'),
            ('<div role="dialog">請先登入才能閱讀全文。</div>', 'access_denied'),
            ('<p>Subscribe to read.</p>', 'access_denied'),
            ('<p>Subscribe to read the full article.</p>', 'access_denied'),
            ('<div role="alert">Please enable JavaScript to read.</div>', 'access_denied'),
            ('<div role="alert">Please enable JavaScript to view this page.</div>', 'access_denied'),
        ]:
            with self.subTest(notice=notice):
                await self.check_read(notice + SCHEMA, expected)

    async def test_translation_in_article(self):
        for example in [
            '<table><tr><td>Login</td><td>登入</td></tr></table>',
            '<dl><dt>Login</dt><dd>登入</dd></dl>',
        ]:
            with self.subTest(example=example):
                page = '<article><p>Example translation</p>' + example + '<p>' + BODY + '</p></article>'
                await self.check_read(page, 'html', ('Login', '登入', BODY.strip()))

    async def test_account_controls_in_site_header(self):
        for header in [
            '<header><button>Sign in</button></header>',
            '<header role="banner"><button>Sign in</button></header>',
            '<header><nav><button>Sign in</button></nav></header>',
        ]:
            with self.subTest(header=header):
                await self.check_read(header + ARTICLE, 'html', ('VISIBLE-SAMPLE', BODY.strip()))

    async def test_declared_restrictions(self):
        for prefix, status in [
            ('<form><input type="password"></form>', 200),
            ('<meta itemprop="isAccessibleForFree" content="false">', 200),
            ('<article class="subscriber-only"></article>', 200),
            ('', 403),
        ]:
            with self.subTest(prefix=prefix, status=status):
                await self.check_read(prefix + SCHEMA + ARTICLE, 'access_denied', status=status)
