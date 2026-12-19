# Architecture / 架構

```mermaid
flowchart TD
  U[Discord members] --> D[Discord transport]
  D --> P{Guild, channel, owner or role?}
  P -- Denied --> X[Local hint or private denial]
  P -- Allowed --> R[Runtime]
  R --> H[Bounded per-user context]
  R --> Q[(SQLite attempt counts)]
  R --> A[Provider contract]
  A --> O[OpenAI-compatible endpoints]
  A --> G[Gemini API and Vertex]
  A --> N[Anthropic Messages]
  A --> B[AWS Bedrock Converse]
  A --> J[Validated JSON output]
```

- `config.py`: validates model/endpoint/credentials/permissions/persona; placeholder defaults intentionally fail closed.
- `discord_bot.py`: slash commands, direct mentions, allowed location and role, same-channel replies, local wrong-channel hints, attachment transport and no bot-to-bot loop.
- `runtime.py` bounds conversation history by `(guild, channel, user, private)` and enforces quota, cooldown and concurrency. The SQLite quota table stores daily counts by user ID. Message content is memory-only, never placed in SQLite.
- `providers.py`: typed `Provider`, optional `AdvancedProvider` and `InteractiveProvider` contracts, `Message`, `Reply`, `Capabilities`; network adapters use mockable HTTP clients or Boto3 for Bedrock. Unexpected provider details are never returned to Discord. No automatic retry to avoid duplicate charges.
- `assets.py`: bounded local extraction, remote signature checks and reusable `MediaPolicy` for exact MIME and byte ceilings. Native adapters advertise a model-selected allowlist; the runtime validates it before quota.
- `routing.py`: guild-specific authorization, trusted `ChannelScope` (actual channel + optional verified thread parent), and bounded hint cooldown. The Discord transport resolves native access first; Runtime rechecks configured route authorization using that scope. The actual channel ID remains the history/reset/cooldown key. Scope is internal transport metadata, never a model or slash argument.
- `output.py`: optional local prose conversion, canonical name/term protection, display-only table rendering and fence-safe message boundaries. JSON bypasses all prose transformations.
- `local_tools.py`: allowlisted arithmetic/time functions; no arbitrary code execution.
- `env_organizer.py`: conservative assignment-preserving formatting with an opt-in backup.
- `cli.py` provides `init`, `check`, `providers`, `organize-env`, `migrate-guilds` and `run`. `setup_wizard.py` applies the same profile validation to the GUI, TUI and CLI.
- `public_links.py` checks destinations and bounds downloads. `page_text.py` extracts static text. `request_safety.py` rechecks access. `link_stream.py` validates a single indexed tool call. Only the transport can supply eligible quoted links. See [public links](PUBLIC-LINKS.md).
- `usage_meter.py` records local aggregate and per-call observations in the quota database. It does not store conversation bodies. See [accounting](USAGE-ACCOUNTING.md).

## Design decisions

1. **Core identity is user configurable**, not hardcoded to the original bot. All credentials/IDs are external to source control.
2. **Provider capabilities are explicit** and conservative. The framework does not route an image or search into a text-only adapter and pretend it has been processed. Optional interactive routing and native media preflight are capability-driven; provider-specific flags and byte ceilings belong inside each adapter. Native media request encoding uses an explicit operator model profile, never a guess from a model name.
3. **Designated routes**: only configured guilds/channels and authorized child threads may interact. Ordinary members are enabled by default within those routes; administrators can restrict a route by role or to the owner.
4. **Privacy and cost**. Admission precedes model generation and public page reads. A single admitted attempt can involve zero, one or several model calls. Discord transport, attachment downloads and an optional startup model check are distinct operations.
5. **One active persona per instance**. Drafts and backups are local files. Selecting a different active Prompt takes effect on restart.
6. **Minimal change from upstream concepts**, but all implementation files have a new clean project structure and independent history. No private assets, original user messages or Git remotes were copied.

## Risks to review before stable release

- A custom `BASE_URL` is an operator-controlled egress destination. It deliberately permits private loopback and explicit insecure host endpoints. Validate trusted config sources and protect keys.
- Local tools cannot execute arbitrary code. The link tool can select only validated indices for the current request. Page content stays untrusted. Future tools need a separate review of permissions and effects.
- Provider-side content logging, backup, retention and billing are not controlled by local `reset`.
- The [dated review](READINESS-2026-12-19.md) records the inspected source, packages and platform limitations. Recheck the actual distribution and environment before a stable release.
