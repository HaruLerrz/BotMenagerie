# Configuration and local testing / 設定與本機測試

Private Prompt setup (development candidate): [SETUP-PROMPT.md](SETUP-PROMPT.md).

The `.env.example` file is the complete commented configuration catalog. Existing installations retain their own `.env`; never replace it with the template or commit any actual credentials. All defaults below are for the generic framework. Values beyond a validated range fail startup rather than silently changing behavior.

## Identity, access and routing / 名稱、權限、路由

| Setting | Default | Purpose |
| --- | --- | --- |
| `BOT_NAME` | `Menagerie` | Canonical name, 1–64 characters; fixed replies and model identity instruction |
| `COMMAND_GROUP` | `menagerie` | Slash group, independent of the visible name |
| `PROMPT_FILE` | `persona.txt` | Operator-authored persona; optional literal `{{BOT_NAME}}` placeholder |
| `GUILDS_JSON` | `[]` | Full guild registry: IDs, member/role rules, single/allowlist/all/denylist; see [channel policies](CHANNEL-POLICIES.md) |
| `REPLY_TO_BOT_ENABLED` | `true` | Same-channel explicit reply without mention requires Message Content Intent |
| `REPLY_CONTEXT_ENABLED` | `true` | Include readable same-channel reference text, independently of non-mentioned reply trigger |
| `THREADS_ENABLED` | `true` | Active child threads inherit parent authorization; actual thread IDs isolate history/reset/hint CD |
| `MESSAGE_CONTENT_INTENT` | `false` | Also enable in Developer Portal if using non-mentioned replies |
| `PUBLIC_DEFAULT` / `ABOUT_PUBLIC` | `true` / `false` | Slash response defaults; help and unauthorized slash hints stay private |
| `WRONG_CHANNEL_HINT_ENABLED` | `true` | Local guidance for eligible users; requires actual target channel view/send permissions |
| `WRONG_CHANNEL_HINT_COOLDOWN_SECONDS` | `600` | 0–604800 seconds, 0 disables cooldown; key is `(guild, source_channel, user)` |
| `WRONG_CHANNEL_HINT_CACHE_CAPACITY` | `10000` | 1–100000 in-memory entries |
| `WRONG_CHANNEL_HINT_TEMPLATE` | English generic prompt | Exactly `{bot_name}` and `{channel}` placeholders; no format expressions |

Each guild has independent access settings; omitted `allow_members` defaults to true. Explicit false remains restricted. Use `botmenagerie migrate-guilds --apply` to migrate existing settings without changing authorization. Example using synthetic IDs:

```dotenv
GUILDS_JSON='[{"guild_id":111,"mode":"single","channel_ids":[222],"allow_members":true,"allowed_role_id":0}]'
BOT_NAME=Starling
COMMAND_GROUP=star
WRONG_CHANNEL_HINT_TEMPLATE="{bot_name} 在 {channel} 等你！"
```

同一人於 A 頻道觸發提示後，B 頻道仍可收到指引；同頻道內受各自的 CD 限制。Slash 提示為私人訊息，不使用公開 CD；兩者都不呼叫 AI、不計入本機提問數。額外伺服器不會透露其他伺服器的頻道。`BOT_NAME` 是正式自稱，角色 Prompt 應與它一致；任意模型生成文字仍無法保證永遠遵從名稱指令。固定文案可依範本本地化，不需要修改程式。

Thread access requires a genuine SDK thread, cached parent in the same guild, both parties' View Channel and Send Messages in Threads permissions, and the bot's Read Message History. Private membership must be locally known or Manage Threads granted; unknown membership denies access. Archived/locked threads are denied and receive no public hint. `THREADS_ENABLED=false` disables AI in threads; usable wrong-channel threads may still receive the independently configured local hint. The bot never explicitly joins or unarchives threads; cached permission checks are not atomic with Discord sends.

討論串沿用指定上級頻道及該伺服器的角色／擁有者授權，記憶、reset 與提醒 CD 仍使用實際串 ID；私人串成員資格不明時拒絕，封存或鎖定串不發公開提醒。關閉討論串 AI 後，可用的錯誤頻道串仍遵循獨立的提醒設定。

Reply context requires both parties' View Channel and Read Message History, matching message/guild/channel IDs, a non-ephemeral explicit reply (not a forward), and at most one 5-second fetch if unresolved. Discord may redact referenced text without Message Content Intent. Quoted text is bounded to 2,000 characters (JSON block <= 2,400), treated as untrusted data and never directly retained in history. The current question controls automatic search/YouTube routing; quoted text does not enable model-requested search. Unavailable text receives a local notice instead of an AI call.

## Runtime settings / 行為數值

| Setting | Default | Valid range |
| --- | --- | --- |
| `USER_DAILY_LIMIT` | 0 | 0–100000 |
| `GROUP_DAILY_LIMIT` | 0 | 0–1000000 |
| `MAX_CONCURRENT` | 3 | 1–20 |
| `COOLDOWN_SECONDS` | 3 | 0–3600 s |
| `COOLDOWN_CACHE_CAPACITY` | 10000 | 1–100000 |
| `HISTORY_TTL_SECONDS` | 86400 | 60–604800 s |
| `HISTORY_TURNS` | 20 | 1–100 |
| `HISTORY_CHARS` | 35000 | 1000–90000 |
| `HISTORY_CAPACITY` | 500 | 1–1000 conversations |
| `QUESTION_MAX_CHARS` | 6000 | 1–6000 |
| `COMBINED_MAX_CHARS` | 80000 | question maximum–80000 |
| `CONTEXT_MAX_CHARS` | 90000 | combined maximum–90000 |
| `MAX_OUTPUT_TOKENS` | 2048 | 64–32768; provider/model may impose a smaller cap |
| `ATTACHMENT_MAX_COUNT` | 2 | 1–2 |
| `ATTACHMENT_MAX_BYTES` | 8388608 | 1–8388608 |
| `ATTACHMENT_MAX_TEXT_CHARS` | 35000 | 1000–35000 |
| `ATTACHMENT_READ_TIMEOUT_SECONDS` | 30 | 1–120 s |
| `ATTACHMENT_PARSE_CONCURRENT` | 1 | 1–4 |
| `REPLY_CHUNK_UNITS` | 1750 | 200–1750 UTF-16 units; header space reserved |
| `REPLY_MAX_PARTS` | 8 | 1–8 |
| `REPLY_FILE_MAX_BYTES` | 7340032 | 1024–7340032 bytes |
| `PROGRESS_UPDATE_SECONDS` | 3 | 1–30 s |
| `PROGRESS_PREVIEW_CHARS` | 800 | 0–800; 0 shows status only |

Quota limits count attempts, not provider credits. `TIMEZONE` controls quota reset and the local clock tool. The normal AI cooldown is independent from the wrong-channel hint cooldown. Security and protocol ceilings, parser expansion limits, and calculator complexity bounds are deliberately not arbitrary unlimited settings.

## Output formatting / 回覆文字與排版

| Setting | Default | Purpose |
| --- | --- | --- |
| `UI_LOCALE` | `zh-TW` | `zh-TW` or `en`; bot messages, commands, usage reports and default wrong-channel hint. Independent of model output; custom hint text is preserved. |
| `OUTPUT_LOCALE` | `none` | `none` or `zh-TW`; OpenCC s2twp with a narrow channel-locative correction |
| `OUTPUT_TERMS_JSON` | `{}` | Up to 32 literal-to-canonical string pairs; same-value pairs protect spelling; BOT_NAME is always protected when transforms run |
| `PROSE_CLEANUP_ENABLED` | `false` | Collapse repeated Chinese apologies and three or more exclamation marks; enable configured emoji cleanup |
| `COLLAPSE_EMOJI_JSON` | `[]` | Up to 16 unique literal emoji strings to collapse when repeated |
| `REMOVE_EMOJI_JSON` | `[]` | Up to 16 unique literal emoji strings to remove |
| `DISCORD_TABLE_FORMAT` | `false` | Convert ordinary pipe tables to readable lists; retain literal code and attachment fallback |

Example for an invented character; use your own canonical name and variants:

```dotenv
BOT_NAME=小葉
UI_LOCALE=zh-TW
OUTPUT_LOCALE=zh-TW
OUTPUT_TERMS_JSON='{"小叶":"小葉","葉子":"葉子"}'
PROSE_CLEANUP_ENABLED=true
COLLAPSE_EMOJI_JSON='["🌱"]'
REMOVE_EMOJI_JSON='["💦"]'
DISCORD_TABLE_FORMAT=true
```

Output normalization is local and does not call an AI model. `zh-TW` uses the installed OpenCC dictionary; it is a Chinese orthography conversion, not translation or language detection. Only natural prose is transformed; code fences, inline code, URLs, Discord entities, and protected literal terms are retained. The model's previews, final text and assistant history are normalized consistently. JSON mode bypasses text conversion and table formatting. Formatting of Discord message bodies does not rewrite history, and oversized content uses the full text attachment. A missing OpenCC dependency when `zh-TW` is selected causes configuration failure. Existing explicit settings remain unchanged.

## Advanced provider behavior / 進階供應商行為

[Public link reading / 公開網址讀取](PUBLIC-LINKS.md) uses a local reader independently of provider search. Each eligible response is limited to 1 MiB and each excerpt to 1,800 characters. 關閉搜尋不會停用網址讀取。如要停用，請保持 `URL_READ_ENABLED=false`。

`EXTRA_ENABLED`, `SEARCH_ENABLED`, `ATTACHMENTS_ENABLED`, `YOUTUBE_ENABLED`, `JSON_ENABLED` and `HISTORY_ENABLED` control existing capabilities, additionally limited by the provider. `ONEMIN_INTERACTIVE_ENABLED=false` is the compatibility-preserving default; enable only for a compatible 1min.AI model. Set `LOCAL_TOOLS_ENABLED=false` to disable the calculator and clock, or `AUTO_SEARCH_TOOL_ENABLED=false` to retain keyword-only automatic search. The ordinary text interactive route can request one Unified search; explicit search, media, and YouTube already use the Unified route. `web=off` disables web search, not separately configured YouTube handling.

| Setting | Default | Valid range |
| --- | --- | --- |
| `URL_READ_ENABLED` | false | true or false, also requires `EXTRA_ENABLED=true` |
| `URL_READ_MAX_LINKS` | 8 | 1–8 per request |
| `TOOL_MAX_ROUNDS` | 3 | 0–3 |
| `TOOL_MAX_CALLS` | 4 | 1–8 per round |
| `ONEMIN_RATE_LIMIT_PER_MINUTE` | 50 | 1–50 |
| `ONEMIN_SEARCH_SITES` | 5 | 1–5 |
| `ONEMIN_SEARCH_MAX_WORDS` | 2000 | 100–2000 |
| `ONEMIN_TIMEOUT_SECONDS` | 125 | 10–180 s |
| `ONEMIN_MODEL_CHECK_ENABLED` | false | Optional authenticated GET /models before Discord command sync; no generation or retry |

Native media configuration (non-1min.AI, default disabled):

| Setting | Default | Valid values |
| --- | --- | --- |
| `NATIVE_MEDIA_TYPES` | empty | comma-separated unique `image/png`, `image/jpeg`, `image/webp`, `application/pdf` |
| `NATIVE_MEDIA_MAX_TOTAL_BYTES` | 8388608 | 1–12582912 raw bytes, additional provider limits apply |

管理員依已確認的模型／端點能力列出 MIME 格式，並維持 `EXTRA_ENABLED=true` 與 `ATTACHMENTS_ENABLED=true`。原生附件路徑只送一次生成請求，不代表已完成真實模型驗收。`NATIVE_MEDIA_TYPES` 不適用於 1min.AI 的既有資產路徑。Bedrock 的保守單檔限制為圖片 3750000 bytes、PDF 4500000 bytes。

A tool-capable 1min.AI text round that completes with nonempty non-JSON prose in JSON mode may make one native JSON formatting call. Native JSON failure, incomplete output or refusal is not retried. Reported token counts may cover only stages with provider usage metadata, never a billing estimate. The model receives the current service capabilities and route as application-supplied facts.

Each additional provider call can incur charges. No automatic retries are introduced. Unsupported model features must not be advertised as certified. JSON output is validated as an object, not native JSON Schema; a truncated text response is marked and incomplete JSON rejected.

## Existing environment formatting / 現有 .env 整理

This is a **repository-checkout-only** workflow. Run it from the checkout directory containing regular `.env` and `.env.example` files; the local `.env.example` defines the ordering. It does not load a packaged-template fallback. A wheel-installed profile created with `botmenagerie init --apply` contains `.env` and `persona.txt`, not `.env.example`; manage those settings with `python -m botmenagerie.setup_wizard tui` or `gui` instead.

```bash
botmenagerie organize-env
botmenagerie organize-env --apply
```

The first command is preview only. The second stores the original bytes in a private `.env.backup-*` file and atomically replaces the existing file; existing assignments and extra keys are preserved, missing settings appear as comments, and no values are printed. Unsupported multiline syntax, duplicate keys and variable expansion are rejected because reordering could alter their semantics. Both backup and temporary filenames are excluded from Git/Docker by `.env.*`. Protect local backups. Recreate the service only if effective environment values change.

## Local validation / 本機驗證

Run in a disposable development environment, not with production keys:

```bash
python -m pip install -e '.[test]'
python -m pytest -q
python -m compileall -q src tests
```

The tests use synthetic settings, mock HTTP responses, temporary SQLite databases and simulated Discord events. If discord.py is installed, a no-network registration test also checks the real command schema. No Discord gateway or paid provider calls are needed. `python -m pytest -q -rs` shows skipped tests.

GitHub is used for source/version management; prefer local verification. Do not enable or invoke GitHub-hosted CI merely to obtain a green check. If an existing workflow has automatic push/PR triggers, disable Actions in repository settings before submitting changes. Actual OS, Docker, provider/model and Discord gateway certification remains separate from these offline tests.

With both Message Content Intent switches enabled, the bot also accepts explicit mentions of its own managed role in the current guild. Other roles are not triggers; this does not grant access.


## Persistent API accounting

Owner-only `/COMMAND_GROUP usage_stats` supports numeric 1/7/30 UTC days, a concise summary, `detailed:true` for percentiles and feature groups, and `export:true` for anonymous CSV. Existing quota remains intact; optional retention settings are documented in [Persistent API accounting](USAGE-ACCOUNTING.md).
