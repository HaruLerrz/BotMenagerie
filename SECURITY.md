# Security

This is a Public Preview. Use a private test channel and keep credentials, personal data and confidential material out of prompts. Members are allowed by default on configured routes. For owner-only testing set `allow_members` to `false` inside each `GUILDS_JSON` entry. A nonzero `allowed_role_id` can restrict members when member access is enabled. `PUBLIC_DEFAULT=false` makes slash replies private by default. Direct mentions can still produce public replies. A wrong-channel hint requires route authorization and actual target view/send permission, with no model call.

- Local text transformations are opt-in, preserve literal code/URLs and do not process JSON mode. A tool-capable JSON completion can trigger a single bounded native-formatting call; no native JSON failure is automatically retried.
- Explicit replies only read one same-channel message when both parties can view and read history; quoted text is untrusted, bounded, and not directly retained in history. No quoted attachment downloads.
- Thread inheritance requires native SDK thread and parent validation, role policy, and Discord view/send/history permissions. Unknown private membership and unusable threads fail closed. No explicit join/unarchive; cached checks before delivery do not eliminate server-side races.
- Store real credentials only in `.env` (ignored by Git), a protected runtime environment, or a secret manager. Never commit tokens or share log files containing private data.
- Use TLS for remote endpoints. Insecure HTTP is an explicit opt-in for trusted local services only; never send third-party API credentials over it.
- Model output and page excerpts are untrusted. Interactive chat can offer bounded arithmetic, the configured clock and one Unified search escalation. The separate link route accepts indices into eligible user-supplied targets. A model cannot supply its own download URL, run shell commands or read files.
- SQLite retains daily attempt counts keyed by user ID and separate [API accounting](docs/USAGE-ACCOUNTING.md) records. Treat the database as private even when exporting only aggregates. Chat history is in memory. `reset` cannot delete provider-side records.
- No automatic retries are used for provider calls, to avoid duplicate spend. Daily request limits are adjustable but **not** a monetary budget cap.
- Before a stable release, repeat the secret, license and advisory review for the exact source and archives. Verify server permission boundaries and user-visible errors.

Report suspected leaks privately to the maintainer. Use GitHub private vulnerability reporting if available. Never post credentials, identifying logs or private links in an issue.

## Advanced feature data boundary (v0.2 preview)

Media bytes are accepted only from the explicitly attached Discord message, with two files maximum and 8 MiB per file. When the operator explicitly enables attachments, 1min.AI uses its own asset-upload route for supported media; other native adapters embed only the allowed PNG/JPEG/WebP/PDF bytes in a single request to the configured provider. Native formats are disabled by default, checked against a configured MIME allowlist and byte limits before quota, and use neutral remote document names. Signature validation is not a complete file-decoding or malware scan. XLSX and textual files are locally extracted with size and expansion budgets; they enter the prompt as **untrusted data**. No model-generated URL is fetched. Remote asset data are not retained in local conversation memory. Unified search metadata is read only from the provider's structured response, never inferred from AI prose. Search and asset uploads can incur additional API charges.

## Public page access

[Link reading](docs/PUBLIC-LINKS.md) is off by default. Turning it on permits outbound HTTPS to eligible public pages. Destinations can see the request and the configured model can receive excerpts. Keep sensitive links out of messages and quoted text. Search settings are independent. Disable interactive selection to require the explicit slash option. Neither filtering nor model intent detection can guarantee privacy.

## Configuration and test boundaries

Environment formatting is opt-in. Keep `.env`, `.env.*`, role files, SQLite data, logs and configuration exports private. Masked exports still contain operational settings. Store profiles in a restricted directory. On Windows check inherited ACLs. Use the [backup instructions](docs/SETUP-PROMPT.md) to restore a profile. Run local tests with synthetic data. The [dated review](docs/READINESS-2026-12-19.md) distinguishes offline SDK checks from real service access.

Default dataclass representations exclude credentials, private persona text, message/response contents, attachment contents/names and search-source URLs. This is a defense against accidental debug disclosure, not encryption or protection against code that explicitly reads those attributes. Vertex regional hostname components are validated before using ADC credentials. The framework-created Bedrock SDK client disables automatic generation retries; externally injected clients are responsible for their own retry policy.
