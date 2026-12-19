"""Synthetic protocol fixtures. The caller supplies the decision, never an intent matcher."""
import json
from unittest.mock import AsyncMock

import httpx

from botmenagerie import runtime
from botmenagerie.onemin import OneminAdapter
from botmenagerie.public_links import LinkResult, links_in
from botmenagerie.runtime import Quota, Runtime
from test_parity import delta, sse


USER = dict(guild_id=101, channel_id=202, user_id=303, private=False)
USAGE = dict(prompt_tokens=11, completion_tokens=4, total_tokens=15)


def declaration(args=''):
    return dict(index=0, id='call_1', type='function',
                function=dict(name='read_public_links', arguments=args))


def continuation(args):
    return dict(index=0, type='function', function=dict(arguments=args))


def selection(indices=(1,), *, grouped=False, usage=True):
    # Empty opening arguments, a repeated function type, split JSON and a
    # separate finish. Event grouping is independent of the function index.
    parts = [declaration(), continuation(''), continuation('{"ind'), continuation('ices":'),
             continuation(json.dumps(indices)), continuation('}')]
    chunks = [parts] if grouped else [[part] for part in parts]
    events = [delta({'tool_calls': chunk}) for chunk in chunks]
    events.append(delta({}, 'tool_calls'))
    if usage:
        events.append(dict(choices=[], usage=USAGE))
    return sse(events)


def answer(text='Mock answer'):
    return sse([delta(dict(content=text), 'stop'), dict(choices=[], usage=USAGE)])


def direct_answer():
    return httpx.Response(200, json=dict(choices=[dict(message=dict(content='Mock answer'),
                                                       finish_reason='stop')], usage=USAGE))


def make_service(config_factory, *responses, **overrides):
    changes = dict(model='qwen3.7-flash', url_read_enabled=True, onemin_interactive_enabled=True,
                   history_enabled=True, cooldown_seconds=0, message_content_intent=True,
                   reply_to_bot_enabled=True, url_read_max_links=8, tool_max_rounds=1)
    config = config_factory('onemin', **(changes | overrides))
    sent = []

    def handle(request):
        assert request.method == 'POST' and request.url.path.endswith('/chat/completions')
        sent.append(json.loads(request.content))
        assert len(sent) <= len(responses), 'Unexpected provider request'
        response = responses[len(sent) - 1]
        return response() if callable(response) else response

    def client():
        return httpx.AsyncClient(transport=httpx.MockTransport(handle))

    adapter = OneminAdapter(config, client=client(), extra_client=client())
    return Runtime(config, adapter, quota=Quota(':memory:')), sent


def decision(config_factory, selected):
    replies = (selection(), answer()) if selected else (answer('No action'),)
    return make_service(config_factory, *replies)


async def exercise_message(config_factory, monkeypatch, message, selected):
    """Exercise the same adapter for a request, refusal, report or ambiguous sentence."""
    rt, sent = decision(config_factory, selected)
    fetch = AsyncMock(return_value=(LinkResult('example.com', 'html', 'Sample text'),))
    monkeypatch.setattr(runtime, 'read_public_links', fetch)
    current = links_in(message, 1)
    quoted = 'https://example.com/source'
    quote = None if current else json.dumps(dict(author='another_member', text='quoted-only ' + quoted))
    try:
        response = await rt.ask(**USER, question=message, auto_links=True, link_quote=bool(quote),
                                quoted_context=quote, link_access_check=lambda: True)
        assert len(sent) == 1 + int(selected)
        assert sent[0]['tool_choice'] == 'auto'
        user = json.loads(sent[0]['messages'][1]['content'])
        assert user['sources'] == [{'index': 1, 'label': ('current' if current else 'quote') + ': example.com'}]
        assert 'quoted-only' not in str(sent) and 'https://' not in str(sent)
        if selected:
            fetch.assert_awaited_once_with(current or (quoted,))
            assert 'Mock answer' in response.text
        else:
            fetch.assert_not_awaited()
            assert 'No links were opened' in response.text and 'read_links=true' in response.text
        assert not rt.history.items
    finally:
        await rt.close()
