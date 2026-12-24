"""Only completed Discord deliveries may enter subsequent ordinary chat requests."""
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from botmenagerie import onemin
from botmenagerie.discord_bot import build_client
from test_parity import Message, fake_discord
from test_search_modes import answer, service
from test_external_preview import DRAFT, TAIL, PreviewWire

pytestmark = pytest.mark.asyncio
QUERY, NEXT, LAST = 'ordinary515', 'after676', 'last86'
FOUND, NOTE, OUT = 'result852', 'external774', '{"ok":"pending321"}'
FIRST = 'pageOne455' * 100 + '\n'
SECOND = 'pageTwo293' * 100 + '\n'
THIRD = 'pageThree712' * 100
PUBLIC, PRIVATE = (101, 202, 303, False), (101, 202, 303, True)


def message(question):
    return Message(content='<@999> ' + question)


def interaction():
    msg = Message()
    return NS(user=msg.author, guild=msg.guild, channel=msg.channel, guild_id=101, channel_id=202,
              response=NS(defer=AsyncMock(), send_message=AsyncMock()), edit_original_response=AsyncMock(),
              followup=NS(send=AsyncMock()))


def revoke(event):
    event.channel.permissions_for = lambda member: NS(
        view_channel=False, send_messages=False, read_message_history=False)


@pytest.fixture
def session(config_factory, monkeypatch):
    fake_discord(monkeypatch)

    @asynccontextmanager
    async def open_chat(response, *, search=True, local=True):
        rt, calls = service(config_factory, stream=[response, answer(LAST)], text=FOUND,
                            progress_preview_chars=160, message_content_intent=True, history_enabled=True,
                            local_tools_enabled=local, auto_search_tool_enabled=search, cooldown_seconds=0,
                            user_daily_limit=2, group_daily_limit=2, reply_chunk_units=1750)
        client = build_client(rt.cfg, rt)
        try:
            await client.setup_hook()
            yield NS(on_message=client.on_message, ask=client.tree.group.commands['ask'],
                     history=rt.history, quota=rt.quota, usage_meter=rt.usage_meter, calls=calls)
        finally:
            await client.close()

    return open_chat


def counts(chat, questions, attempts):
    assert chat.quota.counts(303) == (questions, questions)
    usage = chat.usage_meter.report()
    assert usage['questions'] == questions
    assert usage['calls'] == len(chat.calls) == attempts


async def follow_up(chat, public, delivered=None, *, lookup=False):
    counts(chat, 1, 2 if lookup else 1)
    if public:
        event = message(NEXT)
        await chat.on_message(event)
        edit = event.original.edit
    else:
        event = interaction()
        await chat.ask(event, NEXT, public=False)
        edit = event.edit_original_response
    assert LAST in edit.await_args.kwargs['content']
    counts(chat, 2, 3 if lookup else 2)
    routes = ['completions', 'chat-with-ai'] if lookup else ['completions']
    assert [route for route, _ in chat.calls] == routes + ['completions']
    payload = chat.calls[-1][1]
    turns = [(m['role'], m['content']) for m in payload['messages'] if m['role'] != 'system']
    expected = [('user', QUERY), ('assistant', delivered)] if delivered is not None else []
    assert turns == expected + [('user', NEXT)]
    assert NOTE not in str(payload) and FOUND not in str(payload)
    if delivered is None:
        assert all(s not in str(payload) for s in (DRAFT, QUERY, 'pending321', 'pageOne455', 'pageTwo293', 'pageThree712'))


class Gate(PreviewWire):
    """Withdraw after the draft has been consumed, before the model's decision."""

    async def __aiter__(self):
        first = True
        async for item in super().__aiter__():
            if not first and self.cut:
                revoke(self.msg)
            first = False
            yield item


@pytest.mark.parametrize('ending,cut', [
    ('web_search', False), ('web_search', True), ('calculator', True), ('ok', True),
])
async def test_ordinary_then_tool_or_revocation(session, ending, cut):
    msg = message(QUERY)
    wire = Gate(msg, msg.original.edit, ending)
    wire.cut = cut
    async with session(httpx.Response(200, stream=wire)) as chat:
        with patch.object(onemin, 'run_tool') as execute:
            await chat.on_message(msg)
        execute.assert_not_called()
        assert {'web_search', 'calculator'} <= {t['function']['name'] for t in chat.calls[0][1]['tools']}
        assert wire.before_second is not None
        assert all(DRAFT not in text for text in wire.before_second + wire.edits())
        msg.channel.send.assert_not_awaited()
        if cut:
            assert wire.edits() == wire.before_second
        else:
            assert FOUND in wire.edits()[-1] and QUERY in str(chat.calls[1][1])
        assert not chat.history.get(PUBLIC)
        await follow_up(chat, True, lookup=not cut)
        assert DRAFT not in str(chat.calls[1:])


@pytest.mark.parametrize('denied', ['web_search', 'calculator'])
async def test_model_requests_an_unoffered_tool(session, denied):
    # Channel access is valid. Only the other kind of tool is available.
    msg = message(QUERY)
    wire = PreviewWire(msg, msg.original.edit, denied)
    async with session(httpx.Response(200, stream=wire),
                       search=denied != 'web_search', local=denied != 'calculator') as chat:
        with patch.object(onemin, 'run_tool') as execute:
            await chat.on_message(msg)
        execute.assert_not_called()
        offered = {t['function']['name'] for t in chat.calls[0][1]['tools']}
        assert offered and denied not in offered
        assert wire.before_second is not None and wire.edits()
        assert all(DRAFT not in text for text in wire.before_second + wire.edits())
        msg.channel.send.assert_not_awaited()
        assert not chat.history.get(PUBLIC)
        await follow_up(chat, True)


@pytest.mark.parametrize('search,local', [(True, False), (False, True), (False, False)])
async def test_preview_depends_on_offered_tools(session, search, local):
    msg = message(QUERY)
    wire = PreviewWire(msg, msg.original.edit, 'ok')
    async with session(httpx.Response(200, stream=wire), search=search, local=local) as chat:
        await chat.on_message(msg)
        body = chat.calls[0][1]
        names = {t['function']['name'] for t in body.get('tools', [])}
        assert body['stream'] is True
        assert ('web_search' in names) is search and ('calculator' in names) is local
        assert bool(names) == (search or local)
        assert wire.before_second is not None
        assert any(DRAFT in text for text in wire.before_second) == (not names)
        assert wire.edits()[-1].endswith(DRAFT + TAIL)
        await follow_up(chat, True, DRAFT + TAIL)


@pytest.mark.parametrize('external', [False, True])
@pytest.mark.parametrize('fail', [False, True])
async def test_json_attachment_delivery(session, external, fail):
    event = interaction()
    note = NS(filename='note.txt', size=len(NOTE), read=AsyncMock(return_value=NOTE.encode()))
    during = []

    async def deliver(**kwargs):
        if kwargs.get('attachments'):
            during.append(chat.history.get(PRIVATE))
            if fail:
                raise RuntimeError('synthetic delivery error')

    event.edit_original_response.side_effect = deliver
    async with session(answer(OUT)) as chat:
        await chat.ask(event, QUERY, public=False, json_output=True, web='off',
                       attachment=note if external else None)
        edits = event.edit_original_response.await_args_list
        assert len(edits) == 1 + int(fail)
        doc, = edits[0].kwargs['attachments']
        assert doc.filename == 'answer.json' and doc.data == OUT.encode()
        if fail:
            assert edits[-1].kwargs['content'] and not edits[-1].kwargs.get('attachments')
            assert 'pending321' not in str(edits[-1])
        assert (NOTE in str(chat.calls[0][1])) is external
        assert during == [[]]
        await follow_up(chat, False, None if fail or external else OUT)


@pytest.mark.parametrize('public', [False, True], ids=['slash', 'message'])
@pytest.mark.parametrize('pages,outcome', [
    (1, 'ok'), (1, 'error'), (1, 'revoked'),
    (3, 'ok'), (3, 'error'), (3, 'revoked'),
])
async def test_history_waits_for_every_page(session, public, pages, outcome):
    event = message(QUERY) if public else interaction()
    edit = event.original.edit if public else event.edit_original_response
    send = event.channel.send if public else event.followup.send
    parts = [FIRST, SECOND, THIRD][:pages]
    body = ''.join(parts)
    attempted, during = [], []

    async def deliver(content, **kwargs):
        # Ignore status, bounded preview and error edits. The first full page
        # exceeds the preview cap and each page has its own distinct content.
        if not content.endswith(tuple(parts)):
            return
        attempted.append(content.split('\n', 1)[1])
        during.append(chat.history.get(PUBLIC if public else PRIVATE))
        if len(attempted) == min(2, pages):
            if outcome == 'error':
                raise RuntimeError('synthetic delivery error')
            if outcome == 'revoked':
                revoke(event)

    edit.side_effect = send.side_effect = deliver
    async with session(answer(body)) as chat:
        if public:
            await chat.on_message(event)
        else:
            await chat.ask(event, QUERY, public=False)
        expected = parts if outcome == 'ok' else parts[:2]
        assert attempted == expected and send.await_count == len(expected) - 1
        if not public:
            assert all(c.kwargs['ephemeral'] for c in send.await_args_list)
        if outcome == 'error':
            assert edit.await_args.kwargs['content'] and FIRST not in edit.await_args.kwargs['content']
        if outcome == 'revoked':
            assert edit.await_args.kwargs['content'].endswith(FIRST)
        assert during == [[] for _ in expected]
        await follow_up(chat, public, body if outcome == 'ok' else None)


async def test_already_revoked_message(session):
    msg = message(QUERY)
    revoke(msg)
    async with session(answer(LAST)) as chat:
        await chat.on_message(msg)
        msg.reply.assert_not_awaited()
        msg.channel.send.assert_not_awaited()
        counts(chat, 0, 0)
        assert not chat.history.get(PUBLIC)
        await chat.on_message(message(NEXT))
        counts(chat, 1, 1)
        assert NEXT in str(chat.calls[0]) and QUERY not in str(chat.calls[0])
