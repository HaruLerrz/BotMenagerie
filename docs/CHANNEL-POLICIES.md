## Per-guild channel policy / 各伺服器頻道政策

`DISCORD_GUILD_ID` and `DISCORD_CHANNEL_ID` remain the primary guild and default channel.
`ADDITIONAL_GUILDS_JSON` registers extra guilds (up to 32), each with a `guild_id`, `channel_id`, optional `allow_members` (default true) and `allowed_role_id` (default 0). Invite the bot with appropriate Discord permissions first.

`GUILD_CHANNEL_POLICIES_JSON=[]` keeps every configured guild on its legacy designated channel. To override selected guilds, use a single-line JSON array with integer Discord IDs (examples only):

```dotenv
ADDITIONAL_GUILDS_JSON='[{"guild_id":404,"channel_id":505,"allow_members":true,"allowed_role_id":0}]'
GUILD_CHANNEL_POLICIES_JSON='[{"guild_id":101,"mode":"allowlist","channel_ids":[202,203]},{"guild_id":404,"mode":"denylist","channel_ids":[506]}]'
```

Modes: `allowlist` (nonempty channel ID list), `all` (empty list), `denylist` (all except listed IDs). `all` still responds only to supported triggers such as slash/mention/reply, not every message. Policies cannot enroll unconfigured guilds; invalid/duplicate settings fail at startup. Owner/member/role checks remain in force even in all mode. Threads inherit a verified accessible parent; a denylist blocks both a listed parent and a listed individual thread ID. Blacklisted channels do not receive public guidance or AI calls; slash denial is ephemeral. Explicit policies also require cached native actor and bot visibility/send permissions. History stays separated by guild, actual channel/thread, user and public/private scope; quotas remain service-wide. Restart the bot after editing configuration.

繁中：白名單可多選頻道；全伺服器模式只放寬頻道範圍；黑名單中的頻道與其討論串不公開提示、不送 AI。每個伺服器獨立設定，不改既有角色限制。未設定政策即沿用原指定頻道。

## Windows shutdown
On Windows only, the CLI runs the bot with a process-local selector event loop and a short SSL cleanup drain. This avoids the Proactor teardown path; other platforms retain the existing runner. No global Python settings change. Windows Ctrl+C live acceptance is required before declaring the reported defect resolved.
