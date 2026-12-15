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
- `runtime.py`: bounded conversation history keyed by `(guild, channel, user, private)`, SQLite attempt counts, quota/cooldown/concurrency guards. Message content is memory-only, never placed in SQLite.
- `providers.py`: typed `Provider`, optional `AdvancedProvider` and `InteractiveProvider` contracts, `Message`, `Reply`, `Capabilities`; network adapters use mockable HTTP clients or Boto3 for Bedrock. Unexpected provider details are never returned to Discord. No automatic retry to avoid duplicate charges.
- `assets.py`: bounded local extraction, remote signature checks and reusable `MediaPolicy` for exact MIME and byte ceilings. Native adapters advertise a model-selected allowlist; the runtime validates it before quota.
- `routing.py`: guild-specific authorization, trusted `ChannelScope` (actual channel + optional verified thread parent), and bounded hint cooldown. The Discord transport resolves native access first; Runtime rechecks configured route authorization using that scope. The actual channel ID remains the history/reset/cooldown key. Scope is internal transport metadata, never a model or slash argument.
- `output.py`: optional local prose conversion, canonical name/term protection, display-only table rendering and fence-safe message boundaries. JSON bypasses all prose transformations.
- `local_tools.py`: allowlisted arithmetic/time functions; no arbitrary code execution.
- `env_organizer.py`: conservative assignment-preserving formatting with an opt-in backup.
- `cli.py`: `run`, `check`, `providers`, `organize-env`; no credentials printed.

## Design decisions

1. **Core identity is user configurable**, not hardcoded to the original bot. All credentials/IDs are external to source control.
2. **Provider capabilities are explicit** and conservative. The framework does not route an image or search into a text-only adapter and pretend it has been processed. Optional interactive routing and native media preflight are capability-driven; provider-specific flags and byte ceilings belong inside each adapter. Native media request encoding uses an explicit operator model profile, never a guess from a model name.
3. **Designated routes**: only configured guilds/channels and authorized child threads may interact. Ordinary members are enabled by default within those routes; administrators can restrict a route by role or to the owner.
4. **Privacy and cost**: network calls happen only after access and quota checks, and are not retried automatically. `usage` counts attempts, not provider billing.
5. **One persona per instance in v0.1**. Multiple personas and dynamic provider selection belong to a separate planned feature, not a hidden behavior in v0.1.
6. **Minimal change from upstream concepts**, but all implementation files have a new clean project structure and independent history. No private assets, original user messages or Git remotes were copied.

## Threat surface still requiring review before public release

- A custom `BASE_URL` is an operator-controlled egress destination. It deliberately permits private loopback and explicit insecure host endpoints. Validate trusted config sources and protect keys.
- The local tool allowlist cannot execute arbitrary code or fetch model-chosen URLs. Provider-generated tool arguments are validated and bounded; retrieved content remains untrusted. Future tools require their own permission and side-effect review.
- Provider-side content logging, backup, retention and billing are not controlled by local `reset`.
- Public reuse requires full manual dependency license checks, Git secret scanning, install/compatibility verification and adequate user-facing warnings.
