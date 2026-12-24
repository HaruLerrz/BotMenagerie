"""Keep general capabilities and per-dispatch checks separate."""
from dataclasses import replace
from unittest.mock import patch

import pytest

from botmenagerie.assets import InputFile
from botmenagerie.runtime import AccessError
from link_fixtures import USER
from test_external_isolation import KEY, PIC, previous
from test_parity import call, sse
from test_search_modes import service


pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize('owner', ['runtime', 'adapter'])
@pytest.mark.parametrize('field,limit,allowed', [
    ('attachment_max_count', 1, False),
    ('attachment_max_bytes', 1499, False),
    ('attachment_max_text_chars', 1499, False),
    ('attachment_max_text_chars', 1500, True),
])
async def test_limits_while_waiting_for_upload(config_factory, owner, field, limit, allowed):
    rt, calls = service(config_factory, text='ready', history_enabled=True)
    try:
        before = previous(rt)
        state = rt if owner == 'runtime' else rt.provider
        local = InputFile('data.txt', b'x' * 1500)

        async def change():
            state.cfg = replace(state.cfg, **{field: limit})

        with patch.object(rt.provider, '_acquire', side_effect=change) as gate:
            job = rt.ask(**USER, question='read', files=(PIC, local), web='on')
            if allowed:
                assert (await job).text == 'ready'
            else:
                with pytest.raises(AccessError):
                    await job
        assert gate.await_count == (2 if allowed else 1)
        assert [route for route, _ in calls] == (['assets', 'chat-with-ai'] if allowed else [])
        assert rt.history.get(KEY) == before and rt.quota.counts(303) == (1, 1)
        report = rt.usage_meter.report()
        assert report['questions'] == 1 and report['calls'] == len(calls)
    finally:
        await rt.close()


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('web', ['auto', 'on'])
async def test_search_capabilities_and_per_request_state(config_factory, enabled, web):
    events = [sse([call('web_search')])] if web == 'auto' else []
    rt, calls = service(config_factory, stream=events, history_enabled=enabled, local_tools_enabled=enabled)
    try:
        await rt.ask(**USER, question='check', web=web)
        assert [r for r, _ in calls] == (['completions'] if web == 'auto' else []) + ['chat-with-ai']
        obj = calls[-1][1]['promptObject']
        prefix = obj['prompt'].split('[{"role":', 1)[0]
        assert obj['settings']['webSearchSettings']['webSearch'] is True
        assert obj['settings']['withMemories'] is False and 'web requested: True.' in prefix
        assert 'No chat history or callable tools on this request.' in prefix
        status = 'enabled' if enabled else 'disabled or unsupported'
        assert f'Ordinary chat history {status}.' in prefix
        assert f'Calculator/time support {status}.' in prefix
        assert not rt.history.items and rt.usage_meter.report()['calls'] == len(calls)
    finally:
        await rt.close()
