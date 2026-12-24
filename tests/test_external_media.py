"""Offline direct-adapter and split-config checks. No real HTTP, files or credentials."""
from dataclasses import replace

import pytest

from botmenagerie.assets import AttachmentError, InputFile
from botmenagerie.providers import Message, ProviderError
from botmenagerie.request_safety import AccessRevoked
from botmenagerie.runtime import AccessError, Quota, RequestError, Runtime
from link_fixtures import USER, answer
from test_native_media import PNG, make_adapter
from test_search_modes import service

pytestmark = pytest.mark.asyncio
IMAGE = InputFile('first.png', PNG)
SECOND = InputFile('second.png', PNG)
TEXT = InputFile('part.py', b'x' * 1001)
OLD = 'previous777'


async def blocked(operation, calls, allowed=()):
    """Check the wire even when an exception was raised after an illicit POST."""
    error = None
    try:
        await operation
    except (AccessRevoked, AccessError, AttachmentError, ProviderError, RequestError) as exc:
        error = type(exc).__name__
    assert [str(route) for route, _ in calls] == list(allowed), error
    assert error, 'expected explicit refusal'


@pytest.mark.parametrize('files,limits', [
    pytest.param((TEXT,), {}, id='local-code'),
    pytest.param((IMAGE, TEXT), {}, id='local-second'),
    pytest.param((IMAGE, InputFile('body.txt', b'')), {}, id='empty-second'),
    pytest.param((IMAGE, InputFile('wrong.png', b'not-png')), {}, id='signature-second'),
    pytest.param((IMAGE, InputFile('wrong.pdf', PNG)), {}, id='pdf-signature-second'),
    pytest.param((InputFile('../bad.png', PNG),), {}, id='filename'),
    pytest.param((InputFile('data.bin', b'x'),), {}, id='unsupported'),
    pytest.param((IMAGE, SECOND, IMAGE), {}, id='hard-count'),
    pytest.param((IMAGE, SECOND), {'attachment_max_count': 1}, id='configured-count'),
    pytest.param((IMAGE,), {'attachment_max_bytes': len(PNG) - 1}, id='configured-size'),
    pytest.param((IMAGE,), {'attachments_enabled': False}, id='media-disabled'),
    pytest.param((IMAGE,), {'extra_enabled': False}, id='extra-disabled'),
])
async def test_direct_validates_entire_batch_before_first_upload(config_factory, files, limits):
    rt, calls = service(config_factory, **limits)
    try:
        await blocked(rt.provider.complete_advanced('policy', [], 'describe', files=files), calls)
    finally:
        await rt.close()


@pytest.mark.parametrize('capability,file', [
    ('images', IMAGE), ('documents', InputFile('report.pdf', b'%PDF-1.4'))
])
async def test_direct_denies_unsupported_media_class(config_factory, capability, file):
    rt, calls = service(config_factory)
    try:
        rt.provider.capabilities = replace(rt.provider.capabilities, **{capability: False})
        await blocked(rt.provider.complete_advanced('policy', [], 'describe', files=(file,)), calls)
    finally:
        await rt.close()


@pytest.mark.parametrize('field,web,files,allowed', [
    pytest.param('attachments_enabled', False, (IMAGE,), (), id='before-media'),
    pytest.param('extra_enabled', False, (IMAGE,), (), id='before-media-extra'),
    pytest.param('attachments_enabled', True, (IMAGE,), (), id='before-media-plus-search'),
    pytest.param('attachments_enabled', False, (IMAGE, SECOND), ('assets',), id='before-second'),
    pytest.param('attachments_enabled', False, (IMAGE,), ('assets',), id='before-unified'),
    pytest.param('attachments_enabled', False, (IMAGE,), ('assets', 'chat-with-ai'), id='before-repair'),
    pytest.param('search_enabled', True, (), (), id='before-search'),
    pytest.param('search_enabled', True, (IMAGE,), (), id='before-search-upload'),
    pytest.param('search_enabled', True, (), ('chat-with-ai',), id='before-search-repair'),
    pytest.param('json_enabled', False, (IMAGE,), ('assets', 'chat-with-ai'), id='before-json-repair'),
])
async def test_direct_rechecks_after_wait(config_factory, monkeypatch, field, web, files, allowed):
    repair = 'chat-with-ai' in allowed
    rt, calls = service(config_factory, stream=[answer('{"ok":true}')], text='unformatted')
    adapter = rt.provider
    acquire = adapter._acquire

    async def wait():
        await acquire()
        if len(calls) == len(allowed):
            adapter.cfg = replace(adapter.cfg, **{field: False})

    monkeypatch.setattr(adapter, '_acquire', wait)
    try:
        await blocked(adapter.complete_advanced('policy', [], 'describe', files=files,
                                                web=web, json_output=repair), calls, allowed)
    finally:
        await rt.close()


@pytest.mark.parametrize('web', [False, True])
async def test_direct_unrelated_switch_never_blocks_approved_route(config_factory, web):
    files = () if web else (IMAGE, SECOND)
    rt, calls = service(config_factory, search_enabled=web, attachments_enabled=not web,
                        attachment_max_count=2, attachment_max_bytes=len(PNG))
    try:
        result = await rt.provider.complete_advanced('policy', [Message('user', OLD)], 'describe',
                                                     files=files, web=web)
        assert result.text == 'result' and OLD not in str(calls)
        assert [route for route, _ in calls] == ['assets'] * len(files) + ['chat-with-ai']
        assert calls[-1][1]['promptObject']['settings']['webSearchSettings']['webSearch'] is web
    finally:
        await rt.close()


@pytest.mark.parametrize('family', ['onemin', 'openai'])
@pytest.mark.parametrize('owner', ['runtime', 'adapter'])
@pytest.mark.parametrize('files,strict', [
    pytest.param((IMAGE, SECOND), {'attachment_max_count': 1}, id='remote-count'),
    pytest.param((IMAGE, TEXT), {'attachment_max_count': 1}, id='mixed-count'),
    pytest.param((IMAGE,), {'attachment_max_bytes': len(PNG)-1}, id='remote-bytes'),
    pytest.param((TEXT,), {'attachment_max_bytes': 1000}, id='local-bytes'),
    pytest.param((TEXT,), {'attachment_max_text_chars': 1000}, id='local-decoded'),
    pytest.param((InputFile('note.txt', b'v' * 6000),), {'combined_max_chars': 6000}, id='encoded'),
])
async def test_runtime_honors_stricter_file_policy_before_charging(config_factory, family, owner, files, strict):
    # Build each endpoint with its own policy. Native media caps are cached at construction.
    provider_cfg = strict if owner == 'adapter' else {}
    if family == 'onemin':
        rt, calls = service(config_factory, stream=[answer()], **provider_cfg)
        base = config_factory('onemin')
        rt.cfg = replace(rt.cfg, **(strict if owner == 'runtime' else
                                   {k: getattr(base, k) for k in strict}))
    else:
        calls = []
        cfg, adapter = make_adapter(config_factory, family, calls, **provider_cfg)
        base = config_factory(family)
        cfg = replace(cfg, **(strict if owner == 'runtime' else
                              {k: getattr(base, k) for k in strict}))
        rt = Runtime(cfg, adapter, quota=Quota(':memory:'))
    try:
        await blocked(rt.ask(**USER, question='describe', files=files, web='off'), calls)
        assert not rt._active and not rt.history.items and not rt._last
        assert rt.quota.counts(303) == (0, 0)
        report = rt.usage_meter.report()
        assert report['questions'] == 0 and report['calls'] == 0
    finally:
        await rt.close()


@pytest.mark.parametrize('family', ['onemin', 'openai'])
async def test_runtime_allows_exact_bounds_and_mixed_types(config_factory, family):
    limits = dict(attachment_max_count=2, attachment_max_text_chars=1000, attachment_max_bytes=1000)
    if family == 'onemin':
        rt, calls = service(config_factory, **limits)
    else:
        calls = []
        cfg, adapter = make_adapter(config_factory, family, calls, **limits)
        rt = Runtime(cfg, adapter, quota=Quota(':memory:'))
    try:
        await rt.ask(**USER, question='describe', files=(IMAGE, InputFile('note.txt', b'a'*1000)), web='off')
        assert len(calls) == (2 if family == 'onemin' else 1)
        assert 'a' * 1000 in str(calls[-1][1])
        assert rt.quota.counts(303) == (1, 1) and not rt.history.items
        assert rt.usage_meter.report()['calls'] == len(calls)
    finally:
        await rt.close()
