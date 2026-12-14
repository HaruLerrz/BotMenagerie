# Provider adapters / API 供應商

The items below describe **v0.2.0.dev7 development adapter implementations**, not live integration certification. The base protocols were checked against official documentation on 2026-12-14; model-specific restrictions and the actual availability of regions/models remain to be tested by operators. The `onemin` adapter has a mock-tested remote asset/Unified-search path. The four other native API families now have opt-in inline PNG/JPEG/WebP/PDF request encoding and mock-tested format/size checks. Local text/XLSX extraction works across text adapters. 1min.AI additionally supports opt-in text SSE and allowlisted calculator/current-time/model-requested search tools. Other native tool/streaming and audio implementations remain future work.

| Service / 服務 | `PROVIDER` | Transport / 方式 | Configuration / 設定 | Status / 狀態 |
| --- | --- | --- | --- | --- |
| 1min.AI | `onemin` | OpenAI-compatible `/chat/completions` | `API_KEY`, `MODEL` | Text plus asset upload / Unified API web / YouTube attempt mock-tested; live upstream and billing pending |
| OpenAI | `openai` | Chat Completions | `API_KEY`, `MODEL` | Text adapter mock-tested |
| Azure AI Foundry / Azure OpenAI | `azure` | Foundry/OpenAI v1 Chat Completions | `BASE_URL` to `/openai/v1`, API key, **deployment name** as `MODEL` | Text adapter mock-tested |
| AWS / Amazon Bedrock | `bedrock` | Boto3 `bedrock-runtime.converse` | `AWS_REGION`, model ID, AWS credential chain, `[bedrock]` extra | Mock client tested; live IAM pending |
| Google Cloud / Vertex AI | `vertex` | REST `generateContent` + Google ADC token | `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, model ID, `[vertex]` extra | HTTP and fake-token tested; live ADC pending |
| Google AI Studio / Gemini | `gemini` | Gemini REST `generateContent` | `API_KEY`, model ID | HTTP mock-tested |
| Anthropic | `anthropic` | Messages API | `API_KEY`, model ID | HTTP mock-tested |
| OpenRouter | `openrouter` | OpenAI-compatible Chat Completions | `API_KEY`, model ID | HTTP mock-tested |
| DeepSeek | `deepseek` | OpenAI-compatible Chat Completions | `API_KEY`, model ID | HTTP mock-tested |
| Groq | `groq` | OpenAI-compatible Chat Completions | `API_KEY`, model ID | HTTP mock-tested |
| Ollama | `ollama` | Local OpenAI-compatible Chat Completions | Local model name and optional `BASE_URL` | HTTP mock-tested; local service must already run |
| LM Studio | `lmstudio` | Local OpenAI-compatible Chat Completions | Loaded model name and optional `BASE_URL` | HTTP mock-tested; local server must already run |
| Other compatible services | `openai_compatible` | Custom Chat Completions | HTTPS `BASE_URL`, API key if required, model ID | Operator-specified contract; mock-tested |

**Important limitations:**

1. The OpenAI-compatible adapters use `/chat/completions`, not OpenAI Responses. Some newer models or special endpoints may require different parameters; this is not automatically handled. `max_completion_tokens` is sent to OpenAI/1min/Azure; `max_tokens` to other compatible gateways.
2. Azure Foundry accepts a resource-specific `/openai/v1` URL; a **deployment name** (not necessarily a base model name) goes into `MODEL`.
3. AWS Bedrock uses regional IAM credentials, not a generic API key. Vertex AI uses Application Default Credentials. A Docker image does not automatically inherit host cloud credentials.
4. `BASE_URL` requires HTTPS by default. Plain HTTP is allowed on loopback for self-hosted providers. To use a Docker host's local Ollama/LM Studio server at `host.docker.internal`, set `ALLOW_INSECURE_HTTP=true` deliberately and **never** transmit internet API credentials over plaintext HTTP.
5. `onemin` alone uses its additional `/api/assets` and `/api/chat-with-ai` endpoints for supported remote media, search and YouTube URLs. It never fetches URLs supplied by a model. Enabling web search or uploading remote assets may add cost. Automatic web mode uses freshness-keyword routing by default. Compatible models can opt into `ONEMIN_INTERACTIVE_ENABLED=true` and `AUTO_SEARCH_TOOL_ENABLED=true` to request at most one Unified search from the ordinary text route. `web=off` never exposes the web tool. Native tool calling and SSE are model-dependent, not blanket 1min.AI guarantees.
6. Native inline media is disabled by default; enable only verified MIME formats for the selected model and endpoint as described below. `json_output=true` rejects invalid/duplicate-key objects. For `onemin` Unified mode only, a valid object is returned as-is; otherwise at most one additional JSON-formatting API call is made. It is not schema enforcement or a full semantic guarantee. Search-source metadata is a separate Discord attachment in JSON mode.

## Native inline media (dev4, explicit model profile)

| API family | Request format | Supported encoding in this adapter |
| --- | --- | --- |
| Chat Completions | `image_url` data URI; `file` data URI | PNG/JPEG/WebP, PDF |
| Anthropic Messages | base64 image/document source blocks | PNG/JPEG/WebP, PDF |
| Gemini / Vertex `generateContent` | `inlineData` with MIME and base64 | PNG/JPEG/WebP, PDF |
| Bedrock Converse | SDK bytes in image/document blocks | PNG/JPEG/WebP, PDF |

These are request encoders, **not a claim that every compatible endpoint or model accepts every format**. In particular, OpenAI-compatible gateways may support a subset of Chat Completions content parts. Verify the provider/model combination before opting in. `NATIVE_MEDIA_TYPES=` keeps native media off. A comma-separated allowlist can enable any subset of `image/png,image/jpeg,image/webp,application/pdf`; `NATIVE_MEDIA_MAX_TOTAL_BYTES` defaults to 8388608 raw bytes (valid 1–12582912). Both `EXTRA_ENABLED` and `ATTACHMENTS_ENABLED` must also allow files. The existing per-file/count limits apply; Bedrock has additional conservative 3750000-byte image and 4500000-byte document ceilings. Dimensions, page counts, and context-token budgets can be stricter at the provider. Local signature checks do not fully decode media. GIF and Word remain on the existing 1min.AI asset route when enabled; convert other native-route inputs to an enabled format.

The native route sends only explicitly attached bytes to the configured provider, with neutral document names, in a single request. It does not upload reusable remote files, fetch URLs, automatically retry, or switch to a text-only fallback. No media bytes are put in local history; the model answer and question remain under the normal bounded history policy. Native media does not imply search/YouTube or function tools. JSON remains prompt + object validation, with incomplete output rejected. The runtime checks exact MIME and byte policy before reserving quota.

## Official documentation checked

- [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
- [OpenAI image inputs](https://developers.openai.com/api/docs/guides/images-vision) and [PDF/file inputs](https://developers.openai.com/api/docs/guides/file-inputs)
- [Anthropic image inputs](https://platform.claude.com/docs/en/build-with-claude/vision) and [PDF inputs](https://platform.claude.com/docs/en/build-with-claude/pdf-support)
- [Gemini generateContent REST reference](https://ai.google.dev/api/generate-content)
- [Bedrock Message limits](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Message.html) and [ImageBlock](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_ImageBlock.html)
- [1min.AI OpenAI-compatible](https://docs.1min.ai/docs/api/openai-compatible)
- [1min.AI feature API](https://docs.1min.ai/docs/api/ai-feature-api)
- [Microsoft Foundry Models v1 endpoints](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/endpoints?tabs=python)
- [Gemini API](https://ai.google.dev/gemini-api/docs)
- [Google GenAI / Vertex](https://docs.cloud.google.com/python/docs/reference/vertexai/latest)
- [AWS Bedrock Converse](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html)
- [Anthropic Messages](https://docs.anthropic.com/en/api/messages)

Official documentation for compatible gateways should be rechecked against current provider SDK changes before claiming live support.

## Optional 1min.AI interactive route

`ONEMIN_INTERACTIVE_ENABLED=false` is the backward-compatible default. Explicitly enable it only after checking the selected model's SSE and native function-call support. `LOCAL_TOOLS_ENABLED` controls calculator and configured-timezone access; `AUTO_SEARCH_TOOL_ENABLED` controls model-requested search. `TOOL_MAX_ROUNDS` and `TOOL_MAX_CALLS` bound the loop. Local tools cannot run shell commands, arbitrary Python, filesystem operations or network requests. The web tool accepts an empty object and can only escalate to the fixed Unified adapter; it cannot supply arbitrary URLs. All 1min.AI calls share the configured local rolling rate gate, including text requests, tool rounds, uploads, Unified and JSON formatting. A single local quota attempt can therefore involve several provider requests, each potentially billed by the provider. Tool-loop failure, malformed SSE and incomplete JSON are not silently retried. Real upstream credentials were not used for these tests.

## Extending the adapter contract

Implement `Provider.complete` and `close` for text, and declare `Capabilities` conservatively. `AdvancedProvider` defines the optional media/search route. `InteractiveProvider` defines an optional interactive text route with a progress callback. Set `interactive_text` only when that route is enabled and implemented; `model_requested_search` additionally declares that it can request search. The runtime selects these routes by capabilities, not service name. The administrator search/extra switches and explicit `web=off` still override model-requested search. Claiming an unimplemented route raises an error before the local generation quota is reserved. The bundled 1min.AI adapter derives its interactive capabilities from its own opt-in settings. The native media adapters advertise a `MediaPolicy` (exact MIME allowlist and byte ceilings), which the runtime enforces before quota. A third-party adapter can supply the same policy without adding vendor checks to the runtime. The framework-created Bedrock client uses `total_max_attempts=1` for generation calls; externally injected clients must configure their own retry policy.

For 1min.AI, `ONEMIN_MODEL_CHECK_ENABLED=true` optionally checks the configured model via the authenticated model list at startup. A completed tool-capable text response can receive one native JSON formatting pass if needed; a native JSON failure or truncated response is rejected. Reported usage sums only counters actually returned by the provider.
