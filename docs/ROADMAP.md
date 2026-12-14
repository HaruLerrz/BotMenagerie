# Roadmap / 各階段驗收

## v0.1.0 — Cross-provider text kernel (this package)

- [x] Independent source tree and no original repository history.
- [x] 13 provider choices, four families of text API adapters.
- [x] Unified capability contract and conservative unsupported-feature reporting.
- [x] Configurable persona/name/slash group/permissions/quotas/concurrency.
- [x] Private/public isolation, bounded history, no self-triggering bot loop.
- [x] JSON object parse/duplicate-key validation on text response.
- [x] English + Traditional Chinese setup docs, Docker and cloud-VM instructions.
- [x] Offline tests with fake provider responses.
- [ ] Real Discord dependency import/runtime smoke test (unavailable in build sandbox).
- [ ] Real provider token billing/region/model compatibility verification.
- [ ] Windows/macOS/Linux/ARM64 hardware smoke tests.
- [ ] Dependency license and third-party packaging audit.

## v0.2 — Advanced capability layer (in progress, preview branch)

- [x] Mock-tested 1min.AI asset upload + Unified search / YouTube routing, with source evidence separated from JSON; live account tests remain pending.
- [x] Bounded local attachment ingestion, format signatures, XLSX/text extraction and 1min.AI remote media route, with explicit unsupported-provider errors.
- [x] Provider-level image/file/web/YouTube flags and independent administrator switches; per-model refinements and other modalities remain pending.
- [x] Validated JSON object and at-most-one 1min.AI Unified formatter stage; native per-model JSON Schema still pending.
- [ ] Better cancellation/error reporting, cost/time budget limits and controlled rate gates.
- [x] Configurable identity, independent guild routes, zero-AI wrong-channel hints and per-source-channel cooldown, plus same-channel reply-to-bot routing; simulated Discord event tests.
- [x] Opt-in 1min.AI text SSE, bounded calculator/current-time tools and one model-requested search escalation; mock tests only.
- [x] Configurable runtime limits, environment template and safe opt-in formatting, long-reply splitting/attachment fallback and text truncation labeling.
- [x] Vendor-independent optional interactive adapter contract and mock-tested capability routing, secret-redacted diagnostic representations and SDK retry hardening.
- [x] Opt-in native inline PNG/JPEG/WebP/PDF encoding for Chat Completions, Anthropic Messages, Gemini/Vertex and Bedrock; exact media policies and quota preflight. Real model compatibility remains pending.
- [x] Configurable child-thread authorization and actual-thread history/reset/hint isolation; simulated Discord permission and delivery checks.
- [x] Default-open designated channels with explicit role/owner-only modes, and bounded explicit reply context with permission/identity checks, raw quote exclusion from local history and mock tests.
- [x] Optional local prose normalization and canonical terms, Discord table formatting and fence-safe chunks; per-turn capability context, 1min.AI model-list check and bounded tool-mode JSON composition.
- [ ] Complete functional-parity acceptance, including actual OpenCC and Discord SDK/Gateway behavior and provider/model compatibility. Prioritize this gate before additional scope.
- [ ] Integration test matrix with permitted real API keys, minimal spend, logged request metadata not sensitive payloads.

## v0.3 — Public-release readiness (planned)

- [ ] First-run configurator / interactive wizard with validated defaults and no key disclosure.
- [ ] Multiple personas/commands with explicit access/feature controls.
- [ ] Local Python 3.11/3.12 verification across Windows, macOS and Linux; Docker/ARM64 smoke tests. GitHub-hosted CI is not the default execution path.
- [ ] Full documentation, minimal-permission templates, security policy and release license scan.
- [ ] Create **new** public GitHub repository only after owner's approval and final privacy/security review.

Do not merge future features into the private reference bot by default; BotMenagerie stays a separate project.
