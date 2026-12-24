from link_fixtures import USER, answer
from test_search_modes import service
from botmenagerie.assets import InputFile
import io
import json
import pytest
from openpyxl import Workbook

OLD, DATA, OUT = "oldTurn704", "material815", "answer926"

def content(kind):
    if kind == "xlsx":
        with io.BytesIO() as buf:
            book = Workbook()
            book.active["A1"] = DATA
            book.save(buf)
            book.close()
            return buf.getvalue()
    return DATA.encode()

def verify(kind, mode, calls, saved):
    assert [route for route, _ in calls] == ["completions", "completions"]
    first, second = [body for _, body in calls]
    a, b = map(json.dumps, (first, second))
    tools = lambda body: {t["function"]["name"] for t in body.get("tools", [])}
    assert "web_search" in tools(second) and OLD in b
    if kind == "plain":
        assert OLD in a and OUT in saved and OUT in b
        assert ("web_search" in tools(first)) == (mode == "auto")
        return
    checks = {
        "data delivered": DATA in a,
        "system separate": all(DATA not in str(m) for m in first["messages"]
                               if m.get("role") in ("system", "developer")),
        "no old turns": OLD not in a,
        "no tools": not tools(first),
        "prior retained": OLD in saved,
        "no material saved": DATA not in saved,
        "no answer saved": OUT not in saved,
        "no carryover": DATA not in b and OUT not in b,
    }
    failed = [name for name, ok in checks.items() if not ok]
    assert not failed, ", ".join(failed)

@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["plain", "txt", "xlsx", "quote"])
@pytest.mark.parametrize("mode", ["auto", "off"])
async def test_external_turn(config_factory, kind, mode):
    rt, calls = service(config_factory, stream=[answer(OUT), answer("next")],
                        history_enabled=True, cooldown_seconds=0)
    try:
        key = (101, 202, 303, False)
        rt.history.add(key, OLD, "ok")
        docs = (InputFile("doc." + kind, content(kind)),) if kind in ("txt", "xlsx") else ()
        quote = json.dumps(dict(author="self", text=DATA)) if kind == "quote" else None
        await rt.ask(**USER, question="請簡述", web=mode, files=docs, quoted_context=quote)
        saved = " ".join(x.content for x in rt.history.get(key))
        await rt.ask(**USER, question="下個問題", web="auto")
        verify(kind, mode, calls, saved)
    finally:
        await rt.close()
