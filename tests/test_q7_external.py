"""Independent 4-turn check for explicit search and material isolation."""
import json, pytest
from test_search_modes import service, answer, call, sse, USER, InputFile

def check(calls, mode, report):
    c = 'completions'
    s = 'chat-with-ai'
    assert [x for x, _ in calls] == [c, c, s] + ([s] if mode == 'on' else []) + [c, c]
    assert report['questions'] == 4 and report['calls'] == len(calls)
    payloads = [b for _, b in calls]
    assert all(('web_search' in [t['function']['name'] for t in payloads[i]['tools']] for i in [0, 1, -1]))
    assert all(('firstreply34' in str(payloads[i]) for i in [1, -1]))
    assert all(('firstturn33' not in str(b) and 'firstreply34' not in str(b) and (not b.get('tools')) for b in payloads[2:-1]))
    assert 'searchturn54' in str(payloads[2]) and 'searchturn54' not in str(payloads[3:])
    assert all((b['promptObject']['settings']['webSearchSettings']['webSearch'] and b['promptObject']['settings']['withMemories'] == False for r, b in calls if r == s))
    assert all((x in str(payloads[3]) for x in ['q76', 'quotedcontent67', 'content88']))
    assert all((x not in str(payloads[-1]) for x in ['searchreply55', 'q76', 'quotedcontent67', 'content88', 'externaldraft77', 'externalreply78']))

@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['auto', 'off', 'on'])
async def test_adjacent(config_factory, mode):
    stream = [answer('firstreply34'), sse([call('web_search')]), answer('{"ok":"externalreply78"}'), answer('finalreply99')]
    rt, calls = service(config_factory, stream=stream, text='searchreply55', history_enabled=True, cooldown_seconds=0)
    try:
        await rt.ask(**USER, question='firstturn33')
        await rt.ask(**USER, question='searchturn54')
        await rt.ask(**USER, question='最新消息q76', web=mode, files=(InputFile('note.py', b'print("content88")'),), quoted_context=json.dumps(dict(author='self', text='quotedcontent67')), json_output=True)
        await rt.ask(**USER, question='lastturn98')
        check(calls, mode, rt.usage_meter.report())
    finally:
        await rt.close()
