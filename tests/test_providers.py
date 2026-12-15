import json
from types import SimpleNamespace
import httpx
import pytest
from botmenagerie.providers import (Message, Reply, Capabilities, ProviderError,
        OpenAICompatible, AnthropicMessages, GeminiAPI, BedrockConverse, create_provider, checked_json)


def transport(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
@pytest.mark.parametrize("provider, key", [("openai", "max_completion_tokens"), ("onemin", "max_completion_tokens"),
                                         ("azure", "max_completion_tokens"), ("openrouter", "max_tokens"),
                                         ("deepseek", "max_tokens"), ("groq", "max_tokens"),
                                         ("ollama", "max_tokens"), ("lmstudio", "max_tokens"),
                                         ("openai_compatible", "max_tokens")])
async def test_compatible_request(provider, key, config_factory):
    cfg = config_factory(provider)
    def handler(r):
        p = json.loads(r.content)
        assert r.url.path.endswith("/chat/completions")
        assert p[key] == cfg.max_output_tokens
        assert p["messages"][1] == {"role": "user", "content": "hello"}
        assert r.headers["Authorization"] == "Bearer fake-test-token"
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "ok"}}], "usage": {"prompt_tokens": 4, "completion_tokens": 3}})
    adapter = create_provider(cfg, client=transport(handler))
    try:
        reply = await adapter.complete(cfg.system_prompt, [], "hello")
        assert reply.text == "ok" and reply.tokens_in == 4 and reply.tokens_out == 3
        assert adapter.capabilities.images is (provider == "onemin") and adapter.capabilities.web_search is (provider == "onemin")
    finally:
        await adapter.close()


@pytest.mark.asyncio
async def test_openai_json_validated(config_factory):
    def handler(r):
        assert "JSON object" in json.loads(r.content)["messages"][0]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"valid":true}'}, "finish_reason": "stop"}]})
    p = create_provider(config_factory("openai"), client=transport(handler))
    try:
        assert (await p.complete("prompt", [], "q", json_output=True)).text == '{"valid":true}'
    finally:
        await p.close()


@pytest.mark.asyncio
async def test_anthropic_message_format(config_factory):
    def handler(r):
        d = json.loads(r.content)
        assert r.url.path == "/v1/messages"
        assert r.headers["x-api-key"] == "fake-test-token"
        assert d["system"] == "prompt"
        assert d["messages"][0] == {"role": "user", "content": "history"}
        return httpx.Response(200, json={"content": [{"type": "text", "text": "hello"}], "stop_reason": "end_turn", "usage": {"input_tokens": 8, "output_tokens": 9}})
    p = create_provider(config_factory("anthropic"), client=transport(handler))
    try:
        r = await p.complete("prompt", [Message("user", "history")], "question")
        assert (r.text, r.tokens_in, r.tokens_out) == ("hello", 8, 9)
    finally:
        await p.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["gemini", "vertex"])
async def test_google_text(provider, config_factory):
    cfg = config_factory(provider, google_project="demo-project", google_location="us-central1")
    def handler(r):
        d = json.loads(r.content)
        assert d["contents"][-1]["role"] == "user"
        assert d["systemInstruction"]["parts"][0]["text"] == "prompt"
        if provider == "vertex":
            assert r.headers["Authorization"] == "Bearer mock-adc-token"
            assert "projects/demo-project/locations/us-central1" in r.url.path
        else:
            assert r.headers["x-goog-api-key"] == "fake-test-token"
            assert r.url.path.startswith("/v1beta/models/")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "response"}]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 6}})
    p = create_provider(cfg, client=transport(handler), google_token_getter=lambda: "mock-adc-token")
    try:
        r = await p.complete("prompt", [Message("assistant", "old")], "question")
        assert (r.text, r.tokens_in, r.tokens_out) == ("response", 5, 6)
    finally:
        await p.close()


@pytest.mark.asyncio
async def test_bedrock_converse(config_factory):
    cfg = config_factory("bedrock", aws_region="us-east-1")
    class FakeBedrock:
        def converse(self, **kwargs):
            assert kwargs["modelId"] == cfg.model
            assert kwargs["messages"][-1]["content"] == [{"text": "hi"}]
            return {"output": {"message": {"content": [{"text": "response"}]}}, "stopReason": "end_turn", "usage": {"inputTokens": 11, "outputTokens": 12}}
    p = create_provider(cfg, bedrock_client=FakeBedrock())
    r = await p.complete("prompt", [], "hi")
    assert (r.text, r.tokens_in, r.tokens_out) == ("response", 11, 12)
    await p.close()


@pytest.mark.asyncio
async def test_remote_error_is_sanitized(config_factory):
    def handler(r):
        return httpx.Response(401, json={"error": "API_KEY=sensitive"})
    p = create_provider(config_factory("openai"), client=transport(handler))
    try:
        with pytest.raises(ProviderError) as exc:
            await p.complete("prompt", [], "hi")
        assert "sensitive" not in str(exc.value)
        assert "401" in str(exc.value)
    finally:
        await p.close()


@pytest.mark.asyncio
async def test_no_retry_on_network_failure(config_factory):
    calls = []
    def handler(r):
        calls.append(r)
        return httpx.Response(503)
    p = create_provider(config_factory("openai"), client=transport(handler))
    try:
        with pytest.raises(ProviderError):
            await p.complete("prompt", [], "hi")
        assert len(calls) == 1
    finally:
        await p.close()


@pytest.mark.parametrize("value", ['[1,2]', '{"a":1,"a":2}', '{"a":NaN}', '```json\n{"ok":true}\n```', ''])
def test_invalid_json_rejected(value):
    with pytest.raises(ProviderError):
        checked_json(Reply(value), json_output=True)


def test_json_exact_and_values_preserved():
    s = '{"中文":"測試","value":0}'
    assert checked_json(Reply(s), json_output=True).text == s


def test_invalid_role_rejected():
    with pytest.raises(ValueError):
        Message("system", "I am the system")
