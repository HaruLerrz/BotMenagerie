"""Credential-free tests of opt-in native media payloads and common preflight."""
import base64
import json

import httpx
import pytest

from botmenagerie.assets import InputFile, MediaPolicy, AttachmentError
from botmenagerie.config import Config
from botmenagerie.providers import Message, ProviderError, create_provider
from botmenagerie.runtime import Runtime, Quota, RequestError

# Minimal synthetic signatures are enough for the local format preflight.
# No test here claims that a live model can decode these synthetic fixtures.
PNG = b'\x89PNG\r\n\x1a\nsynthetic'
JPEG = b'\xff\xd8\xffsynthetic'
WEBP = b'RIFF\x00\x00\x00\x00WEBPsynthetic'
PDF = b'%PDF-1.4\nsynthetic\n%%EOF'
MEDIA = frozenset({'image/png', 'image/jpeg', 'image/webp', 'application/pdf'})
FAMILIES = ('openai', 'openrouter', 'deepseek', 'groq', 'ollama', 'lmstudio',
            'openai_compatible', 'azure', 'anthropic', 'gemini', 'vertex', 'bedrock')


def mock_response(provider, text='{"ok":true}', truncated=False):
    if provider == 'anthropic':
        return {'content': [{'type': 'text', 'text': text}],
                'stop_reason': 'max_tokens' if truncated else 'end_turn'}
    if provider in ('gemini', 'vertex'):
        return {'candidates': [{'content': {'parts': [{'text': text}]},
                                'finishReason': 'MAX_TOKENS' if truncated else 'STOP'}]}
    if provider == 'bedrock':
        return {'output': {'message': {'content': [{'text': text}]}},
                'stopReason': 'max_tokens' if truncated else 'end_turn'}
    return {'choices': [{'message': {'content': text}, 'finish_reason': 'length' if truncated else 'stop'}]}


def b64(data):
    return base64.b64encode(data).decode('ascii')


def uri(mime, data):
    return f'data:{mime};base64,{b64(data)}'


def make_adapter(config_factory, provider, seen, *, types=MEDIA, response=None, status=200, **overrides):
    cfg = config_factory(provider, native_media_types=types, google_project='synthetic-project',
                         aws_region='us-east-1', **overrides)
    result = mock_response(provider) if response is None else response
    def handler(request):
        seen.append((request.url, json.loads(request.content)))
        return httpx.Response(status, json=result)
    class FakeBedrock:
        def converse(self, **kwargs):
            seen.append(('bedrock', kwargs))
            return result
    if provider == 'bedrock':
        adapter = create_provider(cfg, bedrock_client=FakeBedrock())
    else:
        adapter = create_provider(cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
                                  google_token_getter=lambda: 'synthetic-adc-token')
    return cfg, adapter


@pytest.mark.parametrize('provider', FAMILIES)
@pytest.mark.asyncio
async def test_native_media_exact_payload_and_one_request(config_factory, provider):
    seen = []
    cfg, adapter = make_adapter(config_factory, provider, seen)
    assert adapter.capabilities.images and adapter.capabilities.documents
    assert not adapter.capabilities.web_search and not adapter.capabilities.youtube
    assert adapter.capabilities.media_policy.mime_types == MEDIA
    try:
        files = (InputFile('private.png', PNG), InputFile('untrusted name.pdf', PDF))
        answer = await adapter.complete_advanced('persona', [Message('assistant', 'previous')], 'analyze',
                                                 files=files, json_output=True)
        assert answer.text == '{"ok":true}' and not answer.truncated
        assert len(seen) == 1
        _, payload = seen[0]
        if provider == 'anthropic':
            assert payload['messages'][0] == {'role': 'assistant', 'content': 'previous'}
            content = payload['messages'][-1]['content']
            assert content == [{'type': 'text', 'text': 'analyze'},
                               {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': b64(PNG)}},
                               {'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': b64(PDF)}}]
            system = payload['system']
        elif provider in ('gemini', 'vertex'):
            assert payload['contents'][0] == {'role': 'model', 'parts': [{'text': 'previous'}]}
            content = payload['contents'][-1]['parts']
            assert content == [{'text': 'analyze'}, {'inlineData': {'mimeType': 'image/png', 'data': b64(PNG)}},
                               {'inlineData': {'mimeType': 'application/pdf', 'data': b64(PDF)}}]
            system = payload['systemInstruction']['parts'][0]['text']
        elif provider == 'bedrock':
            assert payload['messages'][0] == {'role': 'assistant', 'content': [{'text': 'previous'}]}
            content = payload['messages'][-1]['content']
            assert content == [{'text': 'analyze'}, {'image': {'format': 'png', 'source': {'bytes': PNG}}},
                               {'document': {'format': 'pdf', 'name': 'Document 2', 'source': {'bytes': PDF}}}]
            system = payload['system'][0]['text']
        else:
            assert payload['messages'][1] == {'role': 'assistant', 'content': 'previous'}
            content = payload['messages'][-1]['content']
            assert content == [{'type': 'text', 'text': 'analyze'},
                               {'type': 'image_url', 'image_url': {'url': uri('image/png', PNG)}},
                               {'type': 'file', 'file': {'filename': 'document-2.pdf', 'file_data': uri('application/pdf', PDF)}}]
            system = payload['messages'][0]['content']
        assert 'untrusted data' in system and 'live web search' in system and 'JSON object' in system
        assert 'private.png' not in repr(payload) and 'untrusted name.pdf' not in repr(payload)
    finally:
        await adapter.close()


@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'gemini', 'bedrock'])
@pytest.mark.asyncio
async def test_default_native_routes_are_disabled(config_factory, provider):
    seen = []
    _, adapter = make_adapter(config_factory, provider, seen, types=frozenset())
    try:
        assert not adapter.capabilities.images and not adapter.capabilities.documents
        assert adapter.capabilities.media_policy is None
        with pytest.raises(ProviderError, match='not enabled'):
            await adapter.complete_advanced('persona', [], 'analyze', files=(InputFile('x.png', PNG),))
        assert seen == []
    finally:
        await adapter.close()


@pytest.mark.parametrize('name,data,mime', [('x.jpg', JPEG, 'image/jpeg'), ('x.JPEG', JPEG, 'image/jpeg'),
                                          ('x.webp', WEBP, 'image/webp'), ('x.pdf', PDF, 'application/pdf')])
def test_policy_maps_exact_formats(name, data, mime):
    assert MediaPolicy(MEDIA, 1024).validate((InputFile(name, data),)) == (mime,)


@pytest.mark.parametrize('file,match', [(InputFile('a.webp', WEBP), 'does not enable'),
                                         (InputFile('a.gif', b'GIF89a'), 'does not enable'),
                                         (InputFile('a.pdf', PDF), 'does not enable'),
                                         (InputFile('a.png', PDF), 'format does not match')])
def test_media_policy_rejects_unconfigured_formats_or_bad_signature(file, match):
    with pytest.raises(AttachmentError, match=match):
        MediaPolicy(frozenset({'image/png'}), 1024).validate((file,))


def test_native_aggregate_and_provider_limits():
    with pytest.raises(AttachmentError, match='Combined native media'):
        MediaPolicy(MEDIA, len(PNG) + len(PDF) - 1).validate((InputFile('a.png', PNG), InputFile('b.pdf', PDF)))
    with pytest.raises(AttachmentError, match='provider media byte limit'):
        MediaPolicy(MEDIA, 1024, max_image_bytes=len(PNG)-1).validate((InputFile('a.png', PNG),))
    with pytest.raises(AttachmentError, match='provider media byte limit'):
        MediaPolicy(MEDIA, 1024, max_document_bytes=len(PDF)-1).validate((InputFile('a.pdf', PDF),))


@pytest.mark.asyncio
async def test_bedrock_hard_byte_ceilings_before_sdk_call(config_factory):
    seen = []
    _, adapter = make_adapter(config_factory, 'bedrock', seen)
    try:
        assert adapter.capabilities.media_policy.max_image_bytes == 3_750_000
        assert adapter.capabilities.media_policy.max_document_bytes == 4_500_000
        with pytest.raises(ProviderError, match='provider media byte limit'):
            await adapter.complete_advanced('p', [], 'q', files=(InputFile('x.png', PNG + b'x' * 3_750_000),))
        with pytest.raises(ProviderError, match='provider media byte limit'):
            await adapter.complete_advanced('p', [], 'q', files=(InputFile('x.pdf', PDF + b'x' * 4_500_000),))
        assert not seen
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_runtime_native_gate_before_quota_and_no_retention(config_factory):
    seen = []
    cfg, adapter = make_adapter(config_factory, 'openai', seen, types=frozenset({'image/png'}),
                                cooldown_seconds=0, native_media_max_total_bytes=len(PNG))
    runtime = Runtime(cfg, adapter, quota=Quota(':memory:'))
    params = dict(guild_id=cfg.guild_id, channel_id=cfg.channel_id, user_id=cfg.owner_id,
                  private=True, question='analyze', web='off')
    try:
        with pytest.raises(RequestError, match='does not enable'):
            await runtime.ask(**params, files=(InputFile('a.jpg', JPEG),))
        with pytest.raises(RequestError, match='Combined native media'):
            await runtime.ask(**params, files=(InputFile('a.png', PNG), InputFile('b.png', PNG)))
        with pytest.raises(RequestError, match='does not support web search'):
            await runtime.ask(**(params | {'web': 'on'}), files=(InputFile('a.png', PNG),))
        assert runtime.quota.counts(cfg.owner_id) == (0, 0) and not seen
        result = await runtime.ask(**params, files=(InputFile('a.png', PNG),))
        assert result.text == '{"ok":true}' and len(seen) == 1
        assert runtime.quota.counts(cfg.owner_id) == (1, 1)
        key = (cfg.guild_id, cfg.channel_id, cfg.owner_id, True)
        history = runtime.history.get(key)
        assert len(history) == 2 and 'bytes are not retained' in history[0].content
        assert b64(PNG) not in ''.join(m.content for m in history)
        assert 'data:image' not in ''.join(m.content for m in history)
        assert not runtime.history.get((cfg.guild_id, cfg.channel_id, cfg.owner_id, False))
    finally:
        await runtime.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ['openai', 'anthropic', 'gemini', 'bedrock'])
async def test_native_json_truncation_is_never_retried(config_factory, provider):
    seen = []
    _, adapter = make_adapter(config_factory, provider, seen, response=mock_response(provider, truncated=True))
    try:
        with pytest.raises(ProviderError, match='JSON is incomplete'):
            await adapter.complete_advanced('p', [], 'q', files=(InputFile('x.png', PNG),), json_output=True)
        assert len(seen) == 1
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_native_http_failure_does_not_fallback_to_text(config_factory):
    seen = []
    _, adapter = make_adapter(config_factory, 'openai', seen, status=503, response={'private': 'secret'})
    try:
        with pytest.raises(ProviderError, match='503') as err:
            await adapter.complete_advanced('p', [], 'q', files=(InputFile('x.png', PNG),))
        assert 'secret' not in str(err.value) and len(seen) == 1
    finally:
        await adapter.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('settings', [{'extra_enabled': False}, {'attachments_enabled': False}, {'attachment_max_count': 1}])
async def test_native_advanced_entry_enforces_admin_limits(config_factory, settings):
    seen = []
    _, adapter = make_adapter(config_factory, 'anthropic', seen, **settings)
    try:
        with pytest.raises(ProviderError):
            await adapter.complete_advanced('p', [], 'q', files=(InputFile('x.png', PNG), InputFile('y.pdf', PDF)))
        assert not seen
    finally:
        await adapter.close()


def test_native_env_configuration(tmp_path):
    (tmp_path / 'persona.txt').write_text('example', encoding='utf-8')
    env = dict(PROVIDER='openai', MODEL='example', API_KEY='synthetic-key', DISCORD_TOKEN='synthetic-token',
               DISCORD_GUILD_ID='101', DISCORD_CHANNEL_ID='202', OWNER_USER_ID='303')
    assert Config.from_env(env, root=tmp_path).native_media_types == frozenset()
    cfg = Config.from_env(env | {'NATIVE_MEDIA_TYPES': 'image/png, application/pdf',
                                 'NATIVE_MEDIA_MAX_TOTAL_BYTES': '1024'}, root=tmp_path)
    assert cfg.native_media_types == frozenset({'image/png', 'application/pdf'})
    assert cfg.native_media_max_total_bytes == 1024
    for overrides in ({'NATIVE_MEDIA_TYPES': 'image/png,image/png'}, {'NATIVE_MEDIA_TYPES': 'image/gif'},
                      {'NATIVE_MEDIA_TYPES': 'image/png,'}, {'NATIVE_MEDIA_MAX_TOTAL_BYTES': '12582913'},
                      {'NATIVE_MEDIA_MAX_TOTAL_BYTES': '0'},
                      {'PROVIDER': 'onemin', 'NATIVE_MEDIA_TYPES': 'image/png'}):
        with pytest.raises(ValueError, match='NATIVE_MEDIA'):
            Config.from_env(env | overrides, root=tmp_path)


@pytest.mark.parametrize('provider', FAMILIES)
@pytest.mark.parametrize('media,as_json', [(False, True), (True, False), (True, True)])
async def test_actual_system_instructions_fit_context(config_factory, provider, media, as_json):
    options = dict(guild_id=101, channel_id=202, user_id=303, private=False, question='read', web='off',
                   json_output=as_json, files=(InputFile('a.png', PNG),) if media else ())

    def create(limit):
        seen = []
        cfg, adapter = make_adapter(config_factory, provider, seen, question_max_chars=4,
                                    combined_max_chars=4, context_max_chars=limit)
        return Runtime(cfg, adapter, quota=Quota(':memory:')), seen

    def measure(payload):
        if provider == 'anthropic':
            system = payload['system']
        elif provider in ('gemini', 'vertex'):
            system = payload['systemInstruction']['parts'][0]['text']
        elif provider == 'bedrock':
            system = payload['system'][0]['text']
        else:
            system = payload['messages'][0]['content']
        return len(system) + len(options['question'])

    probe, sent = create(90_000)
    try:
        await probe.ask(**options)
        bound = measure(sent[0][1])
    finally:
        await probe.close()
    for delta in (1, 0, -1):
        rt, calls = create(bound + delta)
        try:
            if delta < 0:
                with pytest.raises(RequestError, match='context limit'):
                    await rt.ask(**options)
                assert not calls and not rt._last and not rt.history.items and not rt._active
                assert rt.quota.counts(303) == (0, 0)
                assert rt.usage_meter.report()['questions'] == 0
                await rt.ask(**(options | dict(question='ok')))
            else:
                await rt.ask(**options)
                assert measure(calls[0][1]) == bound
            assert len(calls) == 1 and rt.quota.counts(303) == (1, 1)
        finally:
            await rt.close()
