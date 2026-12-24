"""Discord metadata, downloaded bytes, extracted text and total input are separate limits."""
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import json
import zipfile

import pytest

from botmenagerie.assets import AttachmentError, InputFile, prepare_files
from botmenagerie.discord_bot import build_client, read_files
from botmenagerie.runtime import Quota, RequestError, Runtime
from link_fixtures import USER
from test_parity import FakeProvider
from test_search_modes import service
from test_slash_visibility import group, interaction


@pytest.mark.parametrize('filename,data', [
    ('x.txt', b''), ('a.csv', b'\xef\xbb\xbf'), ('example.txt', b'a' * 2048 + b'\0'),
    ('a\nb.txt', b'x'), ('a\rb.txt', b'x'), ('a\x1fb.txt', b'x'), ('a\x7f.txt', b'x'),
    ('a\x85.txt', b'x'), ('a\u202eb.txt', b'x'), ('bad.xlsx', b'not a workbook'),
])
def test_invalid_attachment(filename, data):
    with pytest.raises(AttachmentError):
        prepare_files([InputFile(filename, data)])


@pytest.mark.parametrize('part', ['word/document.xml', '[Content_Types].xml'])
def test_docx_missing_required_part(part):
    data = BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr(part, '<example/>')
    with pytest.raises(AttachmentError, match='DOCX'):
        prepare_files([InputFile('report.docx', data.getvalue())])


@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig', 'utf-16', 'cp950'])
def test_text_payload_budget_in_decoded_characters(encoding):
    text = '欄位,值\n' * 200
    file = InputFile('test.csv', text.encode(encoding))
    payload = json.loads(prepare_files([file], max_text_chars=len(text)).local_text)
    assert payload['untrusted_attachments'] == [{'filename': 'test.csv', 'text': text}]
    with pytest.raises(AttachmentError):
        prepare_files([file], max_text_chars=len(text) - 1)


@pytest.mark.parametrize('declared,actual,downloads', [(0, b'x', 0), (-1, b'x', 0), (4, b'x', 0),
                                                        (3, b'', 1), (1, b'data', 1)])
async def test_transport_boundaries(config, declared, actual, downloads):
    f = NS(filename='x.txt', size=declared, read=AsyncMock(return_value=actual))
    with pytest.raises(RequestError):
        await read_files([f], replace(config, attachment_max_bytes=3))
    assert f.read.await_count == downloads


@pytest.mark.parametrize('kind', ['zero', 'large', 'name', 'type', 'count'])
async def test_reject_bad_metadata_before_ack_or_download(config, kind):
    cfg = replace(config, attachment_max_count=1 if kind == 'count' else 2)
    rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
    bot = build_client(cfg, rt)
    first, last = (NS(filename='note.txt', size=1, read=AsyncMock(return_value=b'x')) for _ in range(2))
    last.size = {'large': 8 * 1024 * 1024 + 1, 'zero': 0}.get(kind, 1)
    last.filename = {'name': 'bad\n.txt', 'type': 'bad.bin'}.get(kind, 'note.txt')
    try:
        i = interaction()
        await group(bot).get_command('ask').callback(i, 'read', attachment=first, attachment2=last)
        i.response.defer.assert_not_awaited()
        assert i.response.send_message.await_args.kwargs['ephemeral'] is True
        first.read.assert_not_awaited()
        last.read.assert_not_awaited()
        assert rt.quota.counts(303) == (0, 0) and not rt.provider.calls
    finally:
        await bot.close()


@pytest.mark.parametrize('second', [InputFile('empty.txt', b''), InputFile('wrong.pdf', b'wrong'),
                                     InputFile('code.py', b'x' * 35001)])
async def test_invalid_second_prevents_upload_of_both(config_factory, second):
    rt, calls = service(config_factory)
    try:
        with pytest.raises(RequestError):
            await rt.ask(**USER, question='read', files=(InputFile('first.png', b'\x89PNG\r\n\x1a\nrest'), second))
        assert not calls and rt.usage_meter.report()['calls'] == 0
        assert not rt._active and not rt.history.items and rt.quota.counts(303) == (0, 0)
    finally:
        await rt.close()


async def test_payload_vs_combined_and_system_boundaries(config):
    files = (InputFile('a.txt', b'x' * 35000), InputFile('b.py', b'y' * 35000))
    question = 'summarize'
    combined = json.dumps({'question': question, 'untrusted_attachments': [
        {'filename': f.name, 'text': f.data.decode()} for f in files]}, ensure_ascii=False, separators=(',', ':'))
    assert 70000 < len(combined) < config.combined_max_chars

    async def execute(cfg, valid):
        rt = Runtime(cfg, FakeProvider(), quota=Quota(':memory:'))
        try:
            if valid:
                await rt.ask(**USER, question=question, files=files)
                system, _, payload = rt.provider.calls[0]
                assert payload == combined and rt.quota.counts(303) == (1, 1)
                return len(payload) + len(system)
            with pytest.raises(RequestError):
                await rt.ask(**USER, question=question, files=files)
            assert not rt.provider.calls and rt.quota.counts(303) == (0, 0)
        finally:
            await rt.close()

    total = await execute(config, True)
    exact = replace(config, combined_max_chars=len(combined), context_max_chars=total)
    await execute(exact, True)
    await execute(replace(exact, context_max_chars=total - 1), False)
    await execute(replace(exact, combined_max_chars=len(combined) - 1), False)
    await execute(replace(config, attachment_max_text_chars=34999), False)
