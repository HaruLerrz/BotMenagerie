import pytest
from test_link_extraction import BODY, read, script, PAGE, response

pytestmark = pytest.mark.asyncio

async def extract(html):
    return await read(response(html))

@pytest.mark.parametrize("phrase", [
    "請先入座", "請先登入", "訂閱後閱讀", "不需要登入", "並非付費會員限定",
    "啟用 JavaScript", "無須啟用 JavaScript", "Enable JavaScript",
])
async def test_visible_article(phrase):
    line = f"這是教材，文中「{phrase}」是介面用語的範例。"
    r = await extract(f"<article><p>{line}</p><p>{BODY}</p></article>")
    assert r.status == "html" and line in r.text and BODY in r.text

@pytest.mark.parametrize("gate, status", [
    ('<form><input type="password"></form>', "access_denied"),
    ("<p>請先登入</p>", "access_denied"),
    ("<p>Subscribe to continue reading</p>", "access_denied"),
    ('<div class="paywall"></div>', "access_denied"),
    (script({"@type":"NewsArticle","isAccessibleForFree":False}), "access_denied"),
    ("<p>Enable JavaScript to read</p>", "access_denied"),
])
async def test_gate_wins(gate, status):
    data = script({"@type":"Article","url":PAGE,"articleBody":BODY})
    r = await extract(gate + data)
    assert r.status == status and not r.text

@pytest.mark.parametrize("notice", [
    '<meta itemprop="isAccessibleForFree" content="false">',
    script({"@type":"WebPage","url":PAGE,"isAccessibleForFree":False}),
])
async def test_restricted_metadata(notice):
    r = await extract(notice + f"<article><p>{BODY}</p></article>")
    assert r.status == "access_denied" and not r.text

async def test_restricted_container():
    r = await extract(f'<article class="subscriber-only"><p>{BODY}</p></article>')
    assert r.status == "access_denied" and not r.text
