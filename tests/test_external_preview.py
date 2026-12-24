"""Two transport chunks make a draft observable even if a later edit replaces it."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from botmenagerie import onemin, runtime
from botmenagerie.discord_bot import build_client
from test_access_reply import reference
from test_parity import Message, fake_discord
from test_search_modes import service


DRAFT = 'material481'
TAIL = ' done983'
PREVIOUS = 'plain023'
CASES = [('plain', 'ok')] + [
    (source, ending)
    for source in ('file', 'quote', 'reply')
    for ending in ('ok', 'web_search', 'calculator', 'legacy', 'incomplete', 'revoked')
]


def preview_frame(delta, finish=None):
    event = {'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
    return ('data: ' + json.dumps(event) + '\n\n').encode()


class PreviewWire(httpx.AsyncByteStream):
    def __init__(self, msg, edit, ending):
        self.msg, self.edit, self.ending = msg, edit, ending
        self.before_second = None

    def edits(self):
        return [entry.kwargs.get('content', '') for entry in self.edit.await_args_list]

    async def __aiter__(self):
        yield preview_frame({'content': DRAFT})
        # The first frame has already been parsed, the last frame has not arrived.
        self.before_second = self.edits()
        if self.ending == 'revoked':
            self.msg.channel.permissions_for = lambda member: NS(
                view_channel=False, send_messages=False, read_message_history=False)
        if self.ending in ('web_search', 'calculator'):
            args = '{"expression":"2+2"}' if self.ending == 'calculator' else '{}'
            fn = dict(name=self.ending, arguments=args)
            yield preview_frame({'tool_calls': [dict(index=0, id='a', type='function', function=fn)]},
                                'tool_calls')
        elif self.ending == 'legacy':
            yield preview_frame({'function_call': dict(name='web_search', arguments='{}')}, 'stop')
        else:
            yield preview_frame({'content': TAIL}, 'stop')
        if self.ending != 'incomplete':
            yield b'data: [DONE]\n\n'


def verify_preview(wire, calls, source, caplog):
    (route, body), = calls
    assert route == 'completions' and body['stream'] is True
    assert wire.before_second is not None
    edits = wire.edits()
    if source == 'plain':
        assert body.get('tools') and PREVIOUS in str(body)
        # A later frame can still request a tool. Release a verified prefix only
        # after that decision, and still deliver the complete ordinary answer.
        assert all(DRAFT not in part for part in wire.before_second)
        assert any(DRAFT in part for part in edits[:-1])
    else:
        assert not body.get('tools') and PREVIOUS not in str(body)
        assert DRAFT in body['messages'][-1]['content']
        assert all(DRAFT not in part for part in wire.before_second)
    if wire.ending == 'ok':
        assert DRAFT + TAIL in edits[-1]
        if source != 'plain':
            assert all(DRAFT not in part for part in edits[:-1])
    else:
        assert all(DRAFT not in part and TAIL not in part for part in edits)
    assert DRAFT not in caplog.text and PREVIOUS not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize('source,ending', CASES)
async def test_external_preview_boundary(config_factory, monkeypatch, caplog, source, ending):
    fake_discord(monkeypatch)
    msg = Message(content='summarize' if source == 'reply' else '<@999> summarize',
                  mentioned=source != 'reply')
    if source == 'file':
        msg.attachments = [NS(filename='note.txt', size=len(DRAFT), read=AsyncMock(return_value=DRAFT.encode()))]
    elif source == 'reply':
        reference(msg, uid=999, bot=True, text=DRAFT)
    elif source == 'quote':
        reference(msg, text=DRAFT)
    wire = PreviewWire(msg, msg.original.edit, ending)
    rt, calls = service(config_factory, stream=[httpx.Response(200, stream=wire)],
                        progress_preview_chars=160, message_content_intent=True,
                        reply_context_enabled=True, reply_to_bot_enabled=True)
    client = build_client(rt.cfg, rt)
    key = (101, 202, 303, False)
    try:
        rt.history.add(key, PREVIOUS, 'before')
        before = rt.history.get(key)
        with patch.object(onemin, 'run_tool') as execute, patch.object(runtime, 'read_public_links') as read:
            await client.on_message(msg)
        execute.assert_not_called()
        read.assert_not_awaited()
        assert rt.quota.counts(303) == (1, 1) and rt.usage_meter.report()['calls'] == 1
        assert all(entry.kwargs['allowed_mentions'] == 'none' for entry in msg.original.edit.await_args_list)
        if source == 'plain':
            assert rt.history.get(key)[-1].content == DRAFT + TAIL
        else:
            assert rt.history.get(key) == before
        verify_preview(wire, calls, source, caplog)
    finally:
        await client.close()
