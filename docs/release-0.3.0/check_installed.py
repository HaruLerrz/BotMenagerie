"""Check the installed 0.3.0 package and 102 synthetic article cases offline."""
import asyncio
import hashlib
from importlib.metadata import version
import io
import itertools
import json
from pathlib import Path
import sys
import sysconfig


def offline(event, args):
    if event in ("socket.connect", "socket.sendto", "socket.getaddrinfo", "socket.gethostbyname"):
        # Windows asyncio creates a private loopback socket pair.
        if event == "socket.connect" and args[1][0] in ("127.0.0.1", "::1"):
            return
        raise AssertionError("Unexpected network operation")


if not sys.flags.isolated or not __debug__ or sys.prefix == sys.base_prefix:
    raise SystemExit("Use the installed virtual environment with -I -B and assertions enabled")
sys.addaudithook(offline)

import botmenagerie
from botmenagerie import page_text, public_links as reader, runtime, setup_wizard

root = Path(sysconfig.get_path("purelib")).resolve() / "botmenagerie"
assert root.is_relative_to(Path(sys.prefix).resolve())
assert version("botmenagerie") == botmenagerie.__version__ == "0.3.0"
for module in (botmenagerie, reader, page_text, runtime, setup_wizard):
    assert Path(module.__file__).resolve().parent == root
for module, expected in (
    (page_text, "fae6393e9369b6f059e8d6704b34f78f9ea0f66ead3db4b2603c03cf8e904347"),
    (reader, "6a02c8e1a8cb8202077cc433a4b1819330a0eb7cdb9cfa90efbde8f2a89638af"),
    (runtime, "19e3f0d4d7f1bbb15595461588e7070c9c01b17772b4d7dfeb93c8092028924a"),
    (setup_wizard, "b88b307c097f49e5bc0a06527e64c1b0d39a4e42996871e9fc47bdcfe61aeea4"),
):
    assert hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() == expected
files = sorted([*root.glob("*.py"), root / "setup_template.env", root / "persona.txt"])
assert len(files) == 35
inventory = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)
assert hashlib.sha256(inventory.encode("utf-8")).hexdigest() == "178e5bc7a725dc2adb260c8bfbc8face2388c077f796c93f76b7f4628dab2e2a"
print("Verified 35 package files including both templates, version", botmenagerie.__version__)

URL = "https://example.org/notices"


class Page:
    status = 200
    url = URL
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def __init__(self, html):
        self.calls = 0
        self.content = self
        self.stream = io.BytesIO(html.encode("utf-8"))

    async def read(self, n):
        return self.stream.read(n)

    def get(self, url, **kwargs):
        assert url == URL and self.calls == 0
        self.calls += 1
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


def wrap(tag, s):
    return f"<{tag}>{s}</{tag.split()[0]}>"


def cases():
    owners = ["article", 'article itemscope itemtype="https://schema.org/Article"',
              "main", 'section role="article"']
    boxes = ['div class="entry-content"', 'div class="article-body"',
             'div itemprop="articleBody"', 'div class="entry-body"', 'div',
             'div class="post-content"', 'section class="entry-content"']
    orders = [(21, 22, 23), (21, 22, 24), (0, 1, 2, 3)]
    for owner, box, nums in itertools.product(owners, boxes, orders):
        pieces = [str(n) + "號公車因道路施工改由中央車站南口上下車，請乘客提前到站候車。" for n in nums]
        inside = "".join(wrap(box, wrap("p", s)) for s in pieces)
        # Retain the existing behavior of the generic main controls.
        readable = owner != "main" or box == "div"
        yield wrap(owner, inside), " ".join(pieces) if readable else None
    for nums in [(21,22,23), (21,22,24), (23,22,21)]:
        parts = [str(n) + "日開放辦理圖書借閱與證件換發，服務時間為上午九時至下午五時。" for n in nums]
        fields = [wrap(boxes[0], wrap("p", s)) for s in parts]
        yield wrap("article", "".join(fields)), " ".join(parts)
        yield wrap("main", "".join(wrap("article", s) for s in fields)), None
        yield wrap('section role="feed"', "".join(wrap('div role="article"', s) for s in fields)), None
        links = [f'<div class="post-card"><h3><a href="/post/{n}">{s}</a></h3></div>'
                 for n, s in zip(nums, parts)]
        yield wrap("main", "".join(links)), None


def norm(s):
    return " ".join(s.split())


def table():
    yield from cases()
    # The spelling of a field alone does not establish one shared article.
    lines = [str(i) + "資料附錄。" * 7 for i in range(4)]
    fields = "".join(f'<div class="entry__content"><p>{line}</p></div>' for line in lines)
    assert len(" ".join(lines)) == 147
    for parent in ("article", 'div role="article"', "main", 'section role="feed"'):
        yield wrap(parent, fields), " ".join(lines) if "article" in parent else None
    parts = [f"{n}號渡輪因碼頭維修，自即日起改由東岸旅運中心登船，請提早報到。" for n in (7, 8, 9)]
    boxes = [f'<div class="entry-content"><p>{s}</p></div>' for s in parts]
    tail = "補記：北側入口改在週五開放。"
    yield wrap("article", "".join(boxes) + wrap("p", tail)), " ".join(parts + [tail])
    yield wrap("main", "".join(wrap("article", b) for b in boxes)), None


async def check():
    records, failures = [], []
    for k, (body, expected) in enumerate(table(), 1):
        page = Page("<html><body>" + body + "</body></html>")
        row, = await reader.read_public_links((URL,), session_factory=lambda: page)
        report, ok = reader.link_report((row,), indices=(1,))
        start, end = "BEGIN UNTRUSTED PAGE DATA\n", "\nEND UNTRUSTED PAGE DATA"
        sent = json.loads(report.split(start)[1].split(end)[0]) if start in report else ""
        valid = (page.calls == 1 and not row.truncated and
                 ((expected is None and not ok and row.status == "metadata_only" and start not in report)
                  or (expected is not None and ok and row.status == "html" and start in report
                      and norm(sent) == norm(row.text) == norm(expected))))
        if not valid:
            failures.append(k)
        records.append([k, row.status, row.truncated, bool(ok), norm(sent)])
    digest = hashlib.sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest()
    print(len(records) - len(failures), "/", len(records), "failed", failures, "sha256", digest)
    assert digest == "a87155b7b83b9caf88bfe25df1829be512d614b1416257fe2db51ef7008fc781"
    sys.exit(int(bool(failures) or len(records) != 102))


asyncio.run(check())
