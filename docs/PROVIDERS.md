# Provider adapters / API 供應商

**BotMenagerie v0.3.2** provides 13 configuration choices across four text API families. The table describes the implemented adapter and offline coverage. See [dated evidence](READINESS-2026-12-19.md) for the exact tested builds. Test account eligibility, model access, authentication and costs separately before use.

13 個選項代表程式可設定的路徑。表中的 mock 使用合成回應。[v0.2.0 正式版回執](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978)記錄既有帳戶的一次私人文字回答。下述限定組合的真人取文紀錄來自更早的版本。v0.3.2 僅作離線驗證。其餘模型、區域、帳務與進階功能仍需個別驗證。

| Service / 服務 | `PROVIDER` | Transport / 方式 | Configuration / 設定 | Status / 狀態 |
| --- | --- | --- | --- | --- |
| 1min.AI | `onemin` | Chat Completions plus optional Unified and asset endpoints | `API_KEY`, `MODEL` | [逐片狀態、說明摘要與引文時間碼 / Video evidence](YOUTUBE.md) tested offline. Remote uploads, search, YouTube and billing still need separate live checks |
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

## Public links / 網址讀取

- **Explicit / 明示**. With `EXTRA_ENABLED=true` and `URL_READ_ENABLED=true`, all rows can use `ask` with `read_links=true`. Supply URLs in the question. The local reader sends at most one text request when it finds a body and none otherwise. No native tool support is needed.
- **Automatic / 自動**. Only the built-in `onemin` endpoint with `MODEL=qwen3.7-flash`, `ONEMIN_INTERACTIVE_ENABLED=true` and `TOOL_MAX_ROUNDS>0` can offer selection on a mention or reply. The model can decline or select numbered eligible candidates. A second, tool-free call is allowed only with readable content. An unsupported combination gets a local explicit-read hint. Intent can be misclassified.
- **Limits / 界線**. Link reading defaults to off. Up to 8 URLs per batch (configurable 1–8), 2 concurrent reads, a 12-second budget including queueing and redirects, 1 MiB per response and 1,800 characters per excerpt. Only page reading excludes attachments, JSON, forced search and YouTube. Ordinary requests may combine them on supported routes. `web=off` disables search independently. See [link behavior and limitations](PUBLIC-LINKS.md).
- **Evidence / 實測**. [Six earlier cases on the built-in preset](https://github.com/HaruLerrz/BotMenagerie/pull/15#issuecomment-7858930511) used six successful model HTTP requests in total with simulated Discord. They predate the current article extractor. No current live Gateway, universal intent accuracy or charge verification follows from that result.

本機每次獲准的提問計一次，即使取文無正文或上游失敗。明示讀取用 0 或 1 次模型請求，受限自動選取用 1 或 2 次，若更早被本機拒絕則不發送。實際計價以供應商帳務為準。詳見[用量紀錄](USAGE-ACCOUNTING.md)。

### 操作判斷 / Reading the status

`help` 和 `about` 使用與請求相同的功能判定。選項已註冊不代表本機允許，開關已開也不代表適配器具備執行方法。模型、帳戶、額度與費用要另外核對。[首次與日常操作表](CONFIGURATION.md#daily)分開列出工具、模型清單檢查及網址讀取。

`web=auto` starts both 「請查現行版本」 and 「解釋現行程式的變數」 without a direct search. Only an eligible interactive chat without external material can offer `web_search`. A valid, authorized function call can add one Unified search. Text that looks like a function call cannot trigger it. Quoted context and page selection do not offer this tool. Choose `web=off` to prevent search regardless of wording. Choose `web=on` for a direct search where available, including with remote files or YouTube. On a supported 1min.AI route, attachments, search, YouTube and JSON can coexist. Discord reports provider metadata separately, including missing, malformed, empty and unusable sources. Generated links do not count as search evidence. Check the source attachment and freshness warnings before relying on an answer.

## Adapter boundaries / 能力與錯誤

1. Chat Completions adapters use `/chat/completions`. Some models need other protocols or parameters. OpenAI, 1min.AI and Azure receive `max_completion_tokens`. Other compatible endpoints receive `max_tokens`.
2. Azure Foundry accepts a resource-specific `/openai/v1` URL; a **deployment name** (not necessarily a base model name) goes into `MODEL`.
3. Bedrock reads regional IAM credentials and Vertex AI uses Application Default Credentials. Leave the generic `API_KEY` empty for these profiles. Containers need their own narrowly scoped identity.
4. `BASE_URL` requires HTTPS by default. Plain HTTP is allowed on loopback for self-hosted providers. To use a Docker host's local Ollama/LM Studio server at `host.docker.internal`, set `ALLOW_INSECURE_HTTP=true` deliberately and **never** transmit internet API credentials over plaintext HTTP.
5. `onemin` alone uses its additional `/api/assets` and `/api/chat-with-ai` endpoints for supported remote media, search and YouTube URLs. It never fetches URLs supplied by a model. Enabling web search or uploading remote assets may add cost. Automatic mode cannot add search without a tool. A compatible model requires `ONEMIN_INTERACTIVE_ENABLED=true`, `AUTO_SEARCH_TOOL_ENABLED=true`, both search and extra features enabled, and at least one tool round. For a simple text question, choosing search this way uses two provider calls (text then Unified), compared with one for `web=on`. Both count as one local question. `web=off` blocks the search tool. Public link selection has its own controls. Native tool calling and SSE are model-dependent, not blanket 1min.AI guarantees.
6. Native inline media is disabled by default; enable only verified MIME formats for the selected model and endpoint as described below. `json_output=true` rejects invalid/duplicate-key objects. With `onemin`, an invalid object can lead to one extra formatting request in Unified mode or after an ordinary interactive text completion that ended with `stop` while tools were offered. This can happen even if the model used no tool. A tool-free text stream, including a local text attachment or a readable quote without a separate search, gets no formatting retry. Valid JSON objects keep their keys, types and values. A video response presents unverified model output separately from system status and time links. Object validation cannot establish the truth of its contents. Search-source metadata is a separate Discord attachment in JSON mode.

**YouTube** 由 `onemin` 的影片能力與管理員開關共同控制。上游只回文字時，程式逐片標示未確認。公開說明與授權轉錄使用獨立資料途徑。搜尋結果不能當作影片來源。模型可在同一次回覆中建議原句，本機只核對同片原文和時軸，不把匯出送回模型。

Only a YouTube-capable adapter with both gates enabled can reach the [video evidence path](YOUTUBE.md#english-guide). The optional Google metadata lookup remains off by default. It provides public descriptions and titles only. A nonempty local description prevents this lookup. Optional quote proposals share the existing generation and cannot supply a video ID or a seek time. All other adapters keep their existing behaviour.

## Native inline media / 原生附件

| API family | Request format | Supported encoding in this adapter |
| --- | --- | --- |
| Chat Completions | `image_url` data URI; `file` data URI | PNG/JPEG/WebP, PDF |
| Anthropic Messages | base64 image/document source blocks | PNG/JPEG/WebP, PDF |
| Gemini / Vertex `generateContent` | `inlineData` with MIME and base64 | PNG/JPEG/WebP, PDF |
| Bedrock Converse | SDK bytes in image/document blocks | PNG/JPEG/WebP, PDF |

These are request encoders, **not a claim that every compatible endpoint or model accepts every format**. In particular, OpenAI-compatible gateways may support a subset of Chat Completions content parts. Verify the provider/model combination before opting in. `NATIVE_MEDIA_TYPES=` keeps native media off. A comma-separated allowlist can enable any subset of `image/png,image/jpeg,image/webp,application/pdf`; `NATIVE_MEDIA_MAX_TOTAL_BYTES` defaults to 8388608 raw bytes (valid 1–12582912). Both `EXTRA_ENABLED` and `ATTACHMENTS_ENABLED` must also allow files. The existing per-file/count limits apply; Bedrock has additional conservative 3750000-byte image and 4500000-byte document ceilings. Dimensions, page counts, and context-token budgets can be stricter at the provider. Local signature checks do not fully decode media. GIF and Word remain on the existing 1min.AI asset route when enabled; convert other native-route inputs to an enabled format.

The native route sends only explicitly attached bytes to the configured provider, with neutral document names, in a single request. It does not upload reusable remote files, fetch URLs, automatically retry, or switch to a text-only fallback. The request includes no earlier chat. The file, question and answer stay out of local conversation history. Reattach the file to discuss it again. Native media does not imply search/YouTube or function tools. JSON remains prompt + object validation, with incomplete output rejected. The runtime checks exact MIME and byte policy before reserving quota.

## Official references / 供應商文件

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

`ONEMIN_INTERACTIVE_ENABLED=false` is the backward-compatible default. Explicitly enable it only after checking the selected model's SSE and native function-call support. In ordinary chat, `LOCAL_TOOLS_ENABLED` controls calculator and configured-timezone access. `AUTO_SEARCH_TOOL_ENABLED` controls model-requested search. `TOOL_MAX_ROUNDS` and `TOOL_MAX_CALLS` bound the loop. Local tools cannot run shell commands, arbitrary Python, filesystem operations or network requests. The web tool accepts an empty object and can only escalate to the fixed Unified adapter; it cannot supply arbitrary URLs. All 1min.AI calls share the configured local rolling rate gate, including text requests, tool rounds, uploads, Unified and JSON formatting. A single local quota attempt can therefore involve several provider requests, each potentially billed by the provider. Tool-loop failure, malformed SSE and incomplete JSON are not silently retried. These general tool tests used mocks. The live evidence above is confined to the dedicated link route.

## Extending the adapter contract

Implement `Provider.complete` and `close` for text, and declare `Capabilities` conservatively. `AdvancedProvider` defines the optional media/search route. `InteractiveProvider` defines an optional interactive text route with a progress callback. Set `interactive_text` only when that route is enabled and implemented; `model_requested_search` additionally declares that it can request search. The runtime selects these routes by capabilities, not service name. The administrator search/extra switches and explicit `web=off` still override model-requested search. Claiming an unimplemented route raises an error before the local generation quota is reserved. The bundled 1min.AI adapter derives its interactive capabilities from its own opt-in settings. The native media adapters advertise a `MediaPolicy` (exact MIME allowlist and byte ceilings), which the runtime enforces before quota. A third-party adapter can supply the same policy without adding vendor checks to the runtime. Automatic link selection also requires the separate `LinkProvider.complete_links` contract and `link_tool` capability. The framework-created Bedrock client uses `total_max_attempts=1` for generation calls; externally injected clients must configure their own retry policy.

To support file and quote turns, implement a tool-free `complete` or provide `complete_external(system, question, *, json_output=False, progress=None)` for a single stream. The latter can validate its exact first request in `preflight_external(system, question, *, json_output)`. These paths receive no earlier dialogue and must neither declare nor execute tools. Preserve framing for untrusted file and quote data. Never read a URL or request a search from the material or a generated answer.

For a tool-capable interactive adapter, set `Capabilities.local_tool_control=True` only if `preflight_interactive` and `complete_interactive` honor the per-turn `allow_local` flag. An optional `interactive_allowed(operator)` can further restrict the current grant. When search actually runs, send no prior history in that request. Set `Reply.search_requested=True` even without citations. A search status, source list or nonzero entry count also excludes the exchange from history. An unused tool offer does not.

For 1min.AI, `ONEMIN_MODEL_CHECK_ENABLED=true` optionally checks the configured model via the authenticated model list at startup. Unified and eligible interactive text responses can receive one native JSON formatting pass if needed (see item 6 above). A native JSON failure or truncated response is rejected. Reported usage sums only counters actually returned by the provider.
