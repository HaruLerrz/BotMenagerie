# Security

This is a development release. Do not deploy it to a large public server or submit secrets to AI providers without evaluating the trust, costs, retention terms, and permissions. This bot defaults to owner-only access in one explicitly configured guild/channel.

- Store real credentials only in `.env` (ignored by Git), a protected runtime environment, or a secret manager. Never commit tokens or share log files containing private data.
- Use TLS for remote endpoints. Insecure HTTP is an explicit opt-in for trusted local services only; never send third-party API credentials over it.
- Model responses and retrieved content are untrusted. v0.1.0 has no shell tools, arbitrary URL fetching, or model-triggered tool execution.
- SQLite stores daily request counts only, not conversation messages. Conversation history is in-memory and expires; calling `reset` cannot delete provider-side records.
- No automatic retries are used for provider calls, to avoid duplicate spend. Daily request limits are adjustable but **not** a monetary budget cap.
- Before public release: run secret scanning, dependency license and vulnerability checks, review generated archives and Git history, test server permission boundaries and user-visible errors.

To report a vulnerability in a future public repository, use its private security advisory feature rather than posting a secret in an issue.
