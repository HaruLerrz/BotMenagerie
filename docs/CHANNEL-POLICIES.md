# Guild configuration / 伺服器設定

Use one `GUILDS_JSON` array for the entire guild registry. Each guild has its own channel mode, ordinary-member switch and optional role. The first entry is the primary guild for command synchronization; all entries are registered independently. Invite the bot and grant appropriate Discord permissions first.

```dotenv
GUILDS_JSON='[{"guild_id":111,"mode":"all","channel_ids":[],"allow_members":true,"allowed_role_id":0},{"guild_id":222,"mode":"single","channel_ids":[333],"allow_members":true,"allowed_role_id":0}]'
```

All example IDs are synthetic. `single` requires exactly one channel and preserves the original single-channel behavior. `allowlist` requires one or more channel IDs; `all` requires an empty list; `denylist` accepts excluded IDs. `allow_members` defaults to true; false permits only the owner. `allowed_role_id` defaults to 0 (no role requirement); owner access still bypasses the member/role check but never channel restrictions. An optional `channel_id` preserves the previous hint destination (otherwise the first allowed channel or 0). Invalid or duplicate IDs and malformed JSON fail at startup. A nonempty registry is authoritative; an absent or empty registry falls back to legacy configuration. An empty registry without valid legacy guild settings is rejected. Maximum 34 guilds, 256 IDs per policy, 65536 characters of JSON.

Only authorized triggers (slash, mention or supported reply) are handled. Expanded policies enforce native visibility/send permissions; active threads require verified parent access and private membership checks. A denylist blocks listed parents and individual threads; blocked locations receive no public guidance or AI call. Slash denial remains ephemeral. History is scoped by guild, actual channel/thread, user and public/private context. Quotas remain service-wide.

繁中：每個伺服器只需要一個物件。`single` 保留原單頻道、`allowlist` 可多選、`all` 全伺服器、`denylist` 排除指定頻道。成員及身分組限制各自獨立。編輯後重新啟動。

## Migration / 遷移

The migration command defaults to a read-only preview; `--apply` writes atomically after making a private byte-identical backup. It translates legacy routes and policies into the canonical registry, checks the effective routing values round trip, and preserves unrelated assignments. It refuses ambiguous syntax, duplicate keys, interpolation or inherited routing overrides. It does not contact Discord or a model. A nonempty canonical registry already present remains authoritative; the migration removes superseded legacy route keys. Never commit the resulting `.env` or its backups.

Run `python -m botmenagerie.cli migrate-guilds --apply` in the directory containing `.env`. Then `python -m botmenagerie.cli organize-env --apply` if a current `.env.example` is available.

## Windows shutdown
On Windows the CLI uses a process-local selector event loop and bounded TLS drain.
