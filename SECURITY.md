# Security

This is a development release. Do not deploy it to a large public server or submit secrets to AI providers without evaluating the trust, costs, retention terms, and permissions. Ordinary members can use explicitly configured guild/channel routes by default. Set ALLOW_MEMBERS=false (or allow_members=false for an additional route) for owner-only access, or a nonzero role ID for member restrictions. Existing explicit settings are preserved. A wrong-channel hint requires both route authorization and actual target channel view/send permissions; it does not call the provider.

- Local text transformations are opt-in, preserve literal code/URLs and do not process JSON mode. A tool-capable JSON completion can trigger a single bounded native-formatting call; no native JSON failure is automatically retried.
- Explicit replies only read one same-channel message when both parties can view and read history; quoted text is untrusted, bounded, and not directly retained in history. No quoted attachment downloads.
- Thread inheritance requires native SDK thread and parent validation, role policy, and Discord view/send/history permissions. Unknown private membership and unusable threads fail closed. No explicit join/unarchive; cached checks before delivery do not eliminate server-side races.
- Store real credentials only in `.env` (ignored by Git), a protected runtime environment, or a secret manager. Never commit tokens or share log files containing private data.
- Use TLS for remote endpoints. Insecure HTTP is an explicit opt-in for trusted local services only; never send third-party API credentials over it.
- Model responses and retrieved content are untrusted. Opt-in 1min.AI native tool calling permits only bounded arithmetic, configured-timezone clock access and one fixed Unified search escalation. No shell, arbitrary code, arbitrary URL fetching or filesystem access is available to model-generated tool calls.
- SQLite stores daily request counts only, not conversation messages. Conversation history is in-memory and expires; calling `reset` cannot delete provider-side records.
- No automatic retries are used for provider calls, to avoid duplicate spend. Daily request limits are adjustable but **not** a monetary budget cap.
- Before public release: run secret scanning, dependency license and vulnerability checks, review generated archives and Git history, test server permission boundaries and user-visible errors.

To report a vulnerability in a future public repository, use its private security advisory feature rather than posting a secret in an issue.

## Advanced feature data boundary (v0.2 preview)

Media bytes are accepted only from the explicitly attached Discord message, with two files maximum and 8 MiB per file. When the operator explicitly enables attachments, 1min.AI uses its own asset-upload route for supported media; other native adapters embed only the allowed PNG/JPEG/WebP/PDF bytes in a single request to the configured provider. Native formats are disabled by default, checked against a configured MIME allowlist and byte limits before quota, and use neutral remote document names. Signature validation is not a complete file-decoding or malware scan. XLSX and textual files are locally extracted with size and expansion budgets; they enter the prompt as **untrusted data**. No model-generated URL is fetched. Remote asset data are not retained in local conversation memory. Unified search metadata is read only from the provider's structured response, never inferred from AI prose. Search and asset uploads can incur additional API charges.

## Configuration and test boundaries

Environment formatting is opt-in and preserves existing assignments. `.env.backup-*` and `.env.pending-*` are ignored by Git and Docker; never publish them. Reordering multiline values or variable expansions is refused. Mock tests do not require live tokens; run local checks instead of enabling paid hosted runners. The real Discord SDK, gateway, provider endpoints, and platform-specific behavior require separate authorized smoke tests.

Default dataclass representations exclude credentials, private persona text, message/response contents, attachment contents/names and search-source URLs. This is a defense against accidental debug disclosure, not encryption or protection against code that explicitly reads those attributes. Vertex regional hostname components are validated before using ADC credentials. The framework-created Bedrock SDK client disables automatic generation retries; externally injected clients are responsible for their own retry policy.
