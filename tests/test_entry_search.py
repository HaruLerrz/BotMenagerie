"""Exercise the two Discord entry points against a scripted provider, not model semantics."""
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS

import pytest

from botmenagerie.discord_bot import build_client
from test_delivery_commit import PRIVATE, PUBLIC, counts, interaction, message
from test_parity import fake_discord
from test_search_modes import answer as stream, service
from test_tool_handoff import DRAFT, NUMBER, TOOLREF, completion

pytestmark = pytest.mark.asyncio
ENTRY = ('slash', 'mention')
FIRST, ASK = '今天上小松鼠老師的課', '我們今天上什麼課？'
ACK, FOUND = 'recorded741', 'verified318'
NEWS = '請上網查證最新公布的太空任務發射日期。'
GUIDANCE = 'Use the supplied conversation, general knowledge and available local tools'


@pytest.fixture
def session(config_factory, monkeypatch):
    fake_discord(monkeypatch)

    @asynccontextmanager
    async def open_chat(*responses):
        rt, calls = service(config_factory, stream=responses, text=FOUND, message_content_intent=True,
                            history_enabled=True, local_tools_enabled=True, cooldown_seconds=0,
                            user_daily_limit=4, group_daily_limit=4)
        client = build_client(rt.cfg, rt)
        try:
            await client.setup_hook()
            yield NS(on_message=client.on_message, ask=client.tree.group.commands['ask'],
                     history=rt.history, quota=rt.quota, usage_meter=rt.usage_meter, calls=calls)
        finally:
            await client.close()

    return open_chat


async def send(chat, entry, question, expected, *, public=True, web='auto'):
    if entry == 'slash':
        event = interaction()
        await chat.ask(event, question, public=public, web=web)
        edit = event.edit_original_response
    else:
        assert entry == 'mention' and public and web == 'auto'
        event = message(question)
        await chat.on_message(event)
        edit = event.original.edit
    assert expected in edit.await_args.kwargs['content']


def turns(payload):
    assert payload['messages'][0]['role'] == 'system'
    return [(m['role'], m['content']) for m in payload['messages'][1:]]


def memory(chat, key=PUBLIC):
    return [(m.role, m.content) for m in chat.history.get(key)]


def check_search(payload, question):
    obj = payload['promptObject']
    assert obj['settings']['withMemories'] is False
    assert obj['settings']['webSearchSettings']['webSearch'] is True
    assert 'tools' not in obj and 'tools' not in payload
    prompt = obj['prompt']
    assert json.loads(prompt[prompt.index('[{"role":'):]) == [{'role': 'user', 'content': question}]
    assert all(x not in str(payload) for x in (FIRST, ACK, NUMBER, TOOLREF, DRAFT, GUIDANCE))


@pytest.mark.parametrize('first', ENTRY)
@pytest.mark.parametrize('second', ENTRY)
@pytest.mark.parametrize('intro,question,answer', [
    (FIRST, ASK, '小松鼠老師的課。'),
    ('小風拿了一把紫傘。', '他拿了什麼？', '一把紫傘。'),
    ('Our project is named Lantern.', 'What did we name it?', 'Lantern.'),
    ('請在藍色和白色之間選白色。', '所以呢？', '白色。'),
])
async def test_direct_followup(session, first, second, intro, question, answer):
    async with session(stream(ACK), stream(answer)) as chat:
        await send(chat, first, intro, ACK)
        counts(chat, 1, 1)
        pair = [('user', intro), ('assistant', ACK)]
        assert memory(chat) == pair
        await send(chat, second, question, answer)
        counts(chat, 2, 2)
        assert [route for route, _ in chat.calls] == ['completions', 'completions']
        assert turns(chat.calls[0][1]) == [('user', intro)]
        payload = chat.calls[1][1]
        assert turns(payload) == pair + [('user', question)]
        assert {'calculator', 'web_search'} <= {t['function']['name'] for t in payload['tools']}
        assert memory(chat) == pair + [('user', question), ('assistant', answer)]


@pytest.mark.parametrize('first', ENTRY)
@pytest.mark.parametrize('second', ENTRY)
@pytest.mark.parametrize('question,tools', [(ASK, ('web_search',)), (NEWS, ('calculator', 'web_search'))])
async def test_model_can_still_choose_search(session, first, second, question, tools):
    async with session(stream(ACK), completion(*tools), stream('last')) as chat:
        await send(chat, first, FIRST, ACK)
        counts(chat, 1, 1)
        pair = [('user', FIRST), ('assistant', ACK)]
        await send(chat, second, question, FOUND)
        counts(chat, 2, 3)
        assert [route for route, _ in chat.calls] == ['completions', 'completions', 'chat-with-ai']
        assert turns(chat.calls[1][1]) == pair + [('user', question)]
        check_search(chat.calls[2][1], question)
        assert memory(chat) == pair
        await send(chat, first, 'continue814', 'last')
        counts(chat, 3, 4)
        assert turns(chat.calls[-1][1]) == pair + [('user', 'continue814')]
        assert all(x not in str(chat.calls[-1][1]) for x in (question, FOUND, NUMBER, DRAFT, TOOLREF))


async def test_search_guidance_is_for_automatic_mode_only(session):
    async with session(stream(ACK), stream('offline827')) as chat:
        await send(chat, 'slash', FIRST, ACK)
        await send(chat, 'slash', NEWS, 'offline827', web='off')
        saved = memory(chat)
        await send(chat, 'slash', ASK, FOUND, web='on')
        counts(chat, 3, 3)
        assert [route for route, _ in chat.calls] == ['completions', 'completions', 'chat-with-ai']
        auto, off, on = [p for _, p in chat.calls]
        assert turns(off) == [('user', FIRST), ('assistant', ACK), ('user', NEWS)]
        assert memory(chat) == saved and NEWS not in str(on) and 'offline827' not in str(on)
        check_search(on, ASK)
        assert GUIDANCE not in str(off)
        names = {t['function']['name'] for t in off['tools']}
        assert 'calculator' in names and 'web_search' not in names
        assert GUIDANCE in auto['messages'][0]['content']
        description = next(t['function']['description'] for t in auto['tools']
                           if t['function']['name'] == 'web_search')
        assert 'explicitly requested' in description and 'external evidence' in description


async def test_only_the_same_public_context_is_shared(session):
    async with session(stream('private728'), stream('public815'), stream('last')) as chat:
        guild, channel, user, public = PUBLIC
        others = [(guild + 1, channel, user, public), (guild, channel + 1, user, public),
                  (guild, channel, user + 1, public)]
        for key in others:
            chat.history.add(key, 'other517', 'other423')
        await send(chat, 'slash', 'private675', 'private728', public=False)
        assert memory(chat, PRIVATE) == [('user', 'private675'), ('assistant', 'private728')]
        await send(chat, 'mention', 'public287', 'public815')
        assert turns(chat.calls[1][1]) == [('user', 'public287')]
        await send(chat, 'slash', 'continue814', 'last', public=False)
        counts(chat, 3, 3)
        assert turns(chat.calls[2][1]) == [('user', 'private675'), ('assistant', 'private728'),
                                          ('user', 'continue814')]
        assert memory(chat) == [('user', 'public287'), ('assistant', 'public815')]
        assert all(memory(chat, key) == [('user', 'other517'), ('assistant', 'other423')] for key in others)
