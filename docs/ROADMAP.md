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
- [ ] Discord reply-to-bot with mention and relevant channel permissions.
- [ ] Integration test matrix with permitted real API keys, minimal spend, logged request metadata not sensitive payloads.

## v0.3 — Public-release readiness (planned)

- [ ] First-run configurator / interactive wizard with validated defaults and no key disclosure.
- [ ] Multiple personas/commands with explicit access/feature controls.
- [ ] CI tests for Python 3.11/3.12 across Windows, macOS and Ubuntu; Docker/ARM64 smoke tests.
- [ ] Full documentation, minimal-permission templates, security policy and release license scan.
- [ ] Create **new** public GitHub repository only after owner's approval and final privacy/security review.

Do not merge future features into the private reference bot by default; BotMenagerie stays a separate project.
