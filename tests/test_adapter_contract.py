"""Vendor-independent optional capability dispatch and private diagnostic boundaries."""
from dataclasses import replace
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from botmenagerie.assets import InputFile, PreparedFiles
from botmenagerie.config import Config
from botmenagerie.providers import Capabilities, Message, Reply, create_provider
from botmenagerie.runtime import Quota, RequestError, Runtime


class GenericAdapter:
    name = 'example_adapter'

    def __init__(self, caps):
        self.capabilities = caps
        self.complete = AsyncMock(return_value=Reply('plain'))
        self.complete_interactive = AsyncMock(return_value=Reply('interactive'))
        self.complete_advanced = AsyncMock(return_value=Reply('advanced'))
        self.close = AsyncMock()


@pytest.mark.asyncio
@pytest.mark.parametrize('web,search_enabled,advertised,expected_auto', [
    ('auto', True, True, True), ('off', True, True, False),
    ('auto', False, True, False), ('auto', True, False, False),
])
async def test_interactive_route_is_capability_based(config, web, search_enabled, advertised, expected_auto):
    cfg = replace(config, provider='openai_compatible', onemin_interactive_enabled=False,
                  cooldown_seconds=0, search_enabled=search_enabled)
    adapter = GenericAdapter(Capabilities(interactive_text=True, streaming=True, web_search=True,
                                         model_requested_search=advertised))
    runtime = Runtime(cfg, adapter, quota=Quota(':memory:'))
    try:
        reply = await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=True,
                                  question='Explain a concept', web=web)
        assert reply.text == 'interactive'
        assert adapter.complete_interactive.await_args.kwargs['auto_web'] is expected_auto
        adapter.complete.assert_not_awaited()
        adapter.complete_advanced.assert_not_awaited()
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_advanced_route_takes_priority_and_text_only_does_not_guess(config):
    adapter = GenericAdapter(Capabilities(web_search=True, interactive_text=True, model_requested_search=True))
    runtime = Runtime(config, adapter, quota=Quota(':memory:'))
    try:
        answer = await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=True,
                                   question='Find a source', web='on')
        assert answer.text == 'advanced'
        adapter.complete_interactive.assert_not_awaited()
    finally:
        await runtime.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('caps,missing,match', [
    (Capabilities(interactive_text=True), 'complete_interactive', 'interactive text route'),
    (Capabilities(text=False), None, 'does not support text'),
])
async def test_invalid_capability_contract_fails_before_quota(config, caps, missing, match):
    adapter = GenericAdapter(caps)
    if missing:
        setattr(adapter, missing, None)
    runtime = Runtime(config, adapter, quota=Quota(':memory:'))
    try:
        with pytest.raises(RequestError, match=match):
            await runtime.ask(guild_id=101, channel_id=202, user_id=303, private=True, question='Hello')
        assert runtime.quota.counts(303) == (0, 0)
        adapter.complete.assert_not_awaited()
    finally:
        await runtime.close()


def test_sensitive_values_are_not_in_default_representations(config):
    cfg = replace(config, api_key='private-key', discord_token='private-token', system_prompt='private-persona')
    file = InputFile('private-filename.txt', b'private-file-content')
    values = (cfg, Message('user', 'private-message'),
              Reply('private-answer', sources=('https://example.invalid/private-source',)),
              file, PreparedFiles('private-local-text', (file,)))
    for value in values:
        assert 'private-' not in repr(value)
    # Redaction affects representation only, not the data sent to the adapter.
    assert cfg.api_key == 'private-key' and file.data == b'private-file-content'


def test_vertex_region_is_host_safe_and_api_key_placeholders_are_rejected(tmp_path):
    (tmp_path / 'persona.txt').write_text('Example prompt', encoding='utf-8')
    env = dict(PROVIDER='vertex', MODEL='example', GOOGLE_CLOUD_PROJECT='test-project',
               DISCORD_TOKEN='test-token', DISCORD_GUILD_ID='1', DISCORD_CHANNEL_ID='2', OWNER_USER_ID='3')
    for invalid in ('evil.invalid/path', 'bad@region', 'abc.def', 'region/path', ''):
        with pytest.raises(ValueError, match='GOOGLE_CLOUD_LOCATION'):
            Config.from_env(env | {'GOOGLE_CLOUD_LOCATION': invalid}, root=tmp_path)
    for valid in ('global', 'us-central1', 'asia-east1'):
        assert Config.from_env(env | {'GOOGLE_CLOUD_LOCATION': valid}, root=tmp_path).google_location == valid
    with pytest.raises(ValueError, match='API_KEY'):
        Config.from_env(env | {'API_KEY': 'replace_with_your_api_key'}, root=tmp_path)


@pytest.mark.asyncio
async def test_bedrock_default_sdk_configuration_disables_generation_retries(config_factory, monkeypatch):
    seen = {}
    class AWSConfig:
        def __init__(self, **kwargs):
            seen['config'] = kwargs
    def client(service, **kwargs):
        seen['service'] = service
        seen['client'] = kwargs
        return SimpleNamespace(converse=lambda **kw: {'output': {'message': {'content': [{'text': 'ok'}]}},
                                                        'stopReason': 'end_turn'})
    boto3 = ModuleType('boto3')
    boto3.client = client
    botocore = ModuleType('botocore')
    botocore.__path__ = []
    config_module = ModuleType('botocore.config')
    config_module.Config = AWSConfig
    for module in (boto3, botocore, config_module):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    adapter = create_provider(config_factory('bedrock', aws_region='us-east-1'))
    try:
        assert (await adapter.complete('persona', [], 'hello')).text == 'ok'
        assert seen['service'] == 'bedrock-runtime'
        assert seen['config']['retries']['total_max_attempts'] == 1
        assert isinstance(seen['client']['config'], AWSConfig)
    finally:
        await adapter.close()
