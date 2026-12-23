# 操作對照 / Operator reference

本表適用於 v0.3.1。由套件範本、精靈說明、程式直接讀取位置和離線 discord.py 指令樹產生。指令群與公開預設使用出廠值，實際部署請看 `help`。未啟動 Bot，未讀取操作者的設定。

Generated for v0.3.1. Run `python tests/test_operator_reference.py --write` from the checkout after an editable install. Run without `--write` to check. The index shows direct Config reads. Adapter and model support can differ.

`ask` 只接受 `public`。私人選 `public=False`，公開選 `public=True`。省略時依 `PUBLIC_DEFAULT`，出廠公開。換版或切回後，獲准連線時逐伺服器確認同步並重開表單。欄位不符就取消。私人只限制 Discord 顯示。

Use `public=False` for private Discord visibility and `public=True` for channel replies. Omission uses `PUBLIC_DEFAULT` (factory public). Providers may still receive the request. After an authorized switch in either direction, [verify each server](WINDOWS-UPDATE.md#sync) and reopen the form. Cancel if the options differ.

## 六個指令 / Six commands

| 指令與選項 / Option | 預設 / Default | 說明 | Description |
| --- | --- | --- | --- |
| `/menagerie ask` | — | 詢問 AI；請勿提交敏感資料 | Ask the configured AI provider |
| ↳ `question` | 必填 / Required | 你的問題 | Your question |
| ↳ `public` | `true` | 在頻道公開回覆嗎？省略時為 true | Show the reply publicly in this channel? Default: true |
| ↳ `attachment` | — | 圖片、文件、試算表或文字附件（依供應商能力） | Optional image, document, spreadsheet or text file |
| ↳ `attachment2` | — | 第二份附件（選填） | Optional second attachment |
| ↳ `web` (auto, on, off) | `auto` | 搜尋模式：自動、強制、不搜尋 | Search mode: auto, on or off |
| ↳ `json_output` | `false` | 輸出經驗證的 JSON 物件附件 | Return a validated JSON object as an attachment |
| ↳ `read_links` | `false` | 讀取問題內公開 HTTPS 網頁文字 | Read public HTTPS links in the question |
| `/menagerie reset` | — | 清除自己在本頻道的本機對話 | Delete your local context in this channel |
| `/menagerie usage` | — | 查詢今日個人提問次數 | Your daily question attempts, independent of provider billing |
| `/menagerie usage_stats` | — | 僅擁有者可查 API 用量及匿名 CSV（UTC 日期） | Owner-only API accounting by UTC day |
| ↳ `days` | `1` | 輸入 1、7 或 30 天（UTC）；預設今日 | Enter 1, 7 or 30 (UTC); default 1 |
| ↳ `export` | `false` | 附上匿名每日 CSV | Attach anonymous daily CSV |
| ↳ `detailed` | `false` | 顯示百分位數與功能明細 | Include percentiles and feature breakdown |
| `/menagerie help` | — | 操作指南與隱私提醒 | Commands, options and privacy |
| `/menagerie about` | — | 認識 Bot 及目前可用功能 | Bot and provider capabilities |

## 80 個設定 / 80 settings

GUI、TUI 和 CLI 共用設定欄位與驗證。機密、範例及占位內容不列為預設。`GUILDS_JSON=[]` 需補授權路由。API 憑證及內建網址依服務商決定。

All editors share field definitions and validation. Blank defaults can be conditional. Configure a route before starting. See [daily settings](CONFIGURATION.md#daily).

### 登入與識別 / Identity

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `DISCORD_TOKEN` | 機密 / Secret | Discord Bot Token；請自行填入，不會在畫面顯示原文。<br>Your Discord bot token; its contents are masked. | `discord_token`<br>cli.py |
| `OWNER_USER_ID` | 必填 / Required | 機器人擁有者的 Discord 使用者 ID。<br>Discord user ID of the bot owner. | `owner_id`<br>discord_bot.py, routing.py |
| `BOT_NAME` | `Menagerie` | 機器人的正式顯示名稱。<br>The official bot display name. | `bot_name`<br>discord_bot.py, discord_guide.py, output.py |
| `COMMAND_GROUP` | `menagerie` | Discord 斜線指令群組名稱。<br>Discord slash-command group name. | `command_group`<br>discord_bot.py, discord_guide.py |
| `PROMPT_FILE` | `persona.txt` | 目前角色 Prompt 的本機相對路徑；變更後先儲存，再重新載入編輯。<br>Relative local path to the active Prompt; save a changed selection before reloading it. | `system_prompt`<br>runtime.py |
| `GUILDS_JSON` | `[]` | 使用「編輯伺服器」設定授權清單與頻道政策。請明填成員權限。<br>Use Edit servers for single/allowlist/all/denylist policies. Choose member access explicitly. | `guild_routes`<br>discord_bot.py |

### Discord 互動 / Interaction

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `MESSAGE_CONTENT_INTENT` | `false` | 啟用非提及回覆時，也必須在 Discord Developer Portal 開啟 Message Content Intent。<br>Non-mentioned replies also require Message Content Intent in the Discord Developer Portal. | `message_content_intent`<br>discord_bot.py, discord_guide.py |
| `REPLY_TO_BOT_ENABLED` | `true` | 未明確提及時，要開啟 MESSAGE_CONTENT_INTENT 並以文字回覆本 Bot。<br>Unmentioned text replies to this bot also require MESSAGE_CONTENT_INTENT. | `reply_to_bot_enabled`<br>discord_bot.py, discord_guide.py |
| `REPLY_CONTEXT_ENABLED` | `true` | 僅取同頻道單則可讀文字，可能送往模型。不下載引用附件。<br>Read one accessible same-channel quote for the model, without quoted attachments. | `reply_context_enabled`<br>discord_bot.py, discord_guide.py, runtime.py |
| `THREADS_ENABLED` | `true` | 只允許授權父頻道下未封存、未鎖定且雙方有權限的串。各串記憶分開。<br>Allow accessible, unlocked, active threads of authorized parents. Each has separate history. | `threads_enabled`<br>discord_guide.py, routing.py |
| `PUBLIC_DEFAULT` | `true` | 省略 ask 的 public 時，true 發到頻道，false 僅本人可見。兩者都可能外送。<br>When ask omits public, true posts in-channel and false is private. Both can send data to the provider. | `public_default`<br>discord_bot.py, discord_guide.py |
| `ABOUT_PUBLIC` | `false` | true 會在頻道公開 about 的服務商、模型及功能。預設僅本人。<br>True shares the provider, model and features in-channel for about. Private by default. | `about_public`<br>discord_bot.py, discord_guide.py |
| `WRONG_CHANNEL_HINT_ENABLED` | `true` | 有權限的使用者在錯誤頻道提及機器人時，顯示固定導引；不呼叫 AI。<br>Show a fixed hint for authorized mentions in the wrong channel; no AI call is made. | `wrong_channel_hint_enabled`<br>routing.py |
| `WRONG_CHANNEL_HINT_COOLDOWN_SECONDS` | `600` | 提醒冷卻秒數 0～604800；0 表示不冷卻。依使用者、來源頻道與伺服器分開計算。<br>Hint cooldown: 0..604800 seconds (0 = none), per user, source channel and guild. | `wrong_channel_hint_cooldown_seconds`<br>discord_bot.py |
| `WRONG_CHANNEL_HINT_CACHE_CAPACITY` | `10000` | 記憶體內提醒紀錄上限 1～100000；超過時移除最舊紀錄。<br>Hint-cache capacity: 1..100000 entries; oldest entries are evicted. | `wrong_channel_hint_cache_capacity`<br>discord_bot.py |
| `WRONG_CHANNEL_HINT_TEMPLATE` | `{bot_name} is waiting in {channel}. You can find me there!` | 只支援 {bot_name} 與 {channel} 兩個佔位符。<br>Only the literal placeholders {bot_name} and {channel} are supported. | `wrong_channel_hint_template`<br>discord_bot.py |

### 模型與服務 / Provider

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `PROVIDER` | `openai` | 選擇服務商；服務商與模型會決定可用能力。<br>Choose a provider; provider and model determine supported capabilities. | `provider`<br>discord_bot.py, discord_guide.py, onemin.py, providers.py, runtime.py |
| `MODEL` | 必填 / Required | 服務商提供的完整模型 ID。<br>The exact model ID supplied by your provider. | `model`<br>discord_bot.py, discord_guide.py, onemin.py, providers.py, runtime.py |
| `API_KEY` | 機密 / Secret | API 憑證會遮蔽；Bedrock／Vertex 使用 SDK／ADC 身分，本機服務可免金鑰。<br>Masked API credential; Bedrock/Vertex use SDK/ADC identity and local services may be keyless. | `api_key`<br>onemin.py, providers.py |
| `BASE_URL` | 空 / Blank | 自訂相容服務端點；有憑證的公開 API 應使用 HTTPS。<br>Custom compatible endpoint; public APIs with credentials should use HTTPS. | `base_url`<br>onemin.py, providers.py |
| `ALLOW_INSECURE_HTTP` | `false` | 僅供可信任的自行架設端點使用，不適用公開 API 金鑰。<br>For trusted self-hosted endpoints only; not for public API keys. | `config.py` → `_url` |
| `AWS_REGION` | 空 / Blank | Bedrock 使用的 AWS 區域。<br>AWS region used by Bedrock. | `aws_region`<br>providers.py |
| `GOOGLE_CLOUD_PROJECT` | 空 / Blank | Vertex 使用的 Google Cloud 專案 ID。<br>Google Cloud project ID used by Vertex. | `google_project`<br>providers.py |
| `GOOGLE_CLOUD_LOCATION` | `us-central1` | Google Cloud 服務區域。<br>Google Cloud service region. | `google_location`<br>providers.py |
| `MAX_OUTPUT_TOKENS` | `2048` | 單次輸出 Token 上限 64～32768；模型可能有更低上限。<br>Output-token limit: 64..32768; a model may impose a lower limit. | `max_output_tokens`<br>onemin.py, providers.py |

### 額度與記憶 / History

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `USER_DAILY_LIMIT` | `0` | 每人每日提問上限；0＝無本機上限，API 請求仍可能產生費用。<br>Daily per-user request cap; 0 = no local cap. API requests may still cost money. | `user_daily_limit`<br>discord_bot.py, runtime.py |
| `GROUP_DAILY_LIMIT` | `0` | 全服務每日提問上限，0 表示不設本機上限。<br>Daily cap across all servers. Set to 0 for no local cap. | `group_daily_limit`<br>discord_bot.py, runtime.py |
| `MAX_CONCURRENT` | `3` | 同時處理的 AI 請求數；依 Profile 規則驗證。<br>Concurrent AI request count; validated by the profile rules. | `max_concurrent`<br>runtime.py |
| `COOLDOWN_SECONDS` | `3` | 同一使用者 AI 請求間隔，與錯誤頻道提醒冷卻分開計算。<br>Per-user AI request interval, separate from wrong-channel hints. | `cooldown_seconds`<br>runtime.py |
| `COOLDOWN_CACHE_CAPACITY` | `10000` | 請求冷卻記憶體紀錄上限。<br>Maximum number of request-cooldown cache entries. | `cooldown_cache_capacity`<br>runtime.py |
| `HISTORY_TTL_SECONDS` | `86400` | 對話記憶保留秒數。<br>Conversation-history retention in seconds. | `history_ttl_seconds`<br>discord_guide.py, runtime.py |
| `HISTORY_TURNS` | `20` | 每段對話保留的輪數。<br>Conversation turns retained per history. | `history_turns`<br>runtime.py |
| `HISTORY_CHARS` | `35000` | 每段對話記憶的字元上限。<br>Character limit for each conversation history. | `history_chars`<br>runtime.py |
| `HISTORY_CAPACITY` | `500` | 記憶體中保留的對話數上限。<br>Maximum number of conversation histories retained. | `history_capacity`<br>runtime.py |
| `QUESTION_MAX_CHARS` | `6000` | 單次問題字元上限；不得超過協定與安全上限。<br>Question character limit, within protocol and security ceilings. | `question_max_chars`<br>discord_bot.py, runtime.py |
| `COMBINED_MAX_CHARS` | `80000` | 問題與附件合計字元上限。<br>Combined question-and-attachment character limit. | `combined_max_chars`<br>onemin.py, runtime.py |
| `CONTEXT_MAX_CHARS` | `90000` | 傳給模型的對話上下文字元上限。<br>Conversation-context character limit sent to the model. | `context_max_chars`<br>onemin.py, runtime.py |
| `DATA_DIR` | `./data` | 本機資料目錄。<br>Local data directory. | `data_dir`<br>runtime.py |
| `USAGE_DETAIL_DAYS` | `30` | API 用量明細保留天數；採 UTC 日。<br>API usage-detail retention in UTC days. | `usage_detail_days`<br>runtime.py |
| `USAGE_DAILY_DAYS` | `365` | 每日用量彙總保留天數。<br>Daily usage-summary retention in days. | `usage_daily_days`<br>runtime.py |
| `USAGE_MAX_DETAIL_ROWS` | `100000` | 用量明細列數上限；最舊且已彙總的列會移除。<br>Usage-detail row cap; oldest already-aggregated rows are evicted. | `usage_max_detail_rows`<br>runtime.py |
| `TIMEZONE` | `UTC` | 每日額度重設與 current_time 工具使用的 IANA 時區。<br>IANA timezone for daily quota reset and the current_time tool. | `timezone_name`<br>discord_bot.py, onemin.py, runtime.py |

### 附件與輸出 / Limits

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `ATTACHMENT_MAX_COUNT` | `2` | 附件數上限；協定最多 2 件。<br>Attachment-count limit; protocol ceiling is 2. | `attachment_max_count`<br>discord_bot.py, discord_guide.py, onemin.py, providers.py, runtime.py |
| `ATTACHMENT_MAX_BYTES` | `8388608` | 單件附件位元組上限；協定最多 8 MiB。<br>Per-attachment byte limit; protocol ceiling is 8 MiB. | `attachment_max_bytes`<br>discord_bot.py, discord_guide.py, onemin.py, providers.py, runtime.py |
| `ATTACHMENT_MAX_TEXT_CHARS` | `35000` | 附件解析文字字元上限。<br>Parsed attachment-text character limit. | `attachment_max_text_chars`<br>runtime.py |
| `ATTACHMENT_READ_TIMEOUT_SECONDS` | `30` | 附件讀取逾時秒數。<br>Attachment-read timeout in seconds. | `attachment_read_timeout_seconds`<br>discord_bot.py |
| `ATTACHMENT_PARSE_CONCURRENT` | `1` | 同時解析附件的工作數上限。<br>Maximum concurrent attachment parsers. | `attachment_parse_concurrent`<br>runtime.py |
| `REPLY_CHUNK_UNITS` | `1750` | 每段 Discord 回覆的 UTF-16 單位數：200～1750。<br>UTF-16 units per Discord reply chunk: 200..1750. | `reply_chunk_units`<br>discord_bot.py |
| `REPLY_MAX_PARTS` | `8` | 文字回覆最多分成幾段。<br>Maximum number of reply chunks. | `reply_max_parts`<br>discord_bot.py |
| `REPLY_FILE_MAX_BYTES` | `7340032` | 回覆附件的位元組上限。<br>Maximum reply-file size in bytes. | `reply_file_max_bytes`<br>discord_bot.py |
| `PROGRESS_UPDATE_SECONDS` | `3` | 回覆進度更新間隔秒數。<br>Progress-update interval in seconds. | `progress_update_seconds`<br>discord_bot.py |
| `PROGRESS_PREVIEW_CHARS` | `800` | 進度預覽字元數；0＝只顯示狀態，不顯示內容。<br>Progress-preview characters; 0 = status only, without content. | `progress_preview_chars`<br>discord_bot.py, onemin.py |
| `UI_LOCALE` | `zh-TW` | 精靈與 Bot 介面及新草稿可選 zh-TW 或 en。終端操作為英文，既有角色與輸出轉換分開。<br>Choose zh-TW or en for the GUI, bot and new drafts. Terminals stay in English. Existing roles and output conversion are separate. | `ui_locale`<br>discord_bot.py, discord_guide.py, runtime.py |
| `OUTPUT_LOCALE` | `none` | 選用本機輸出轉換；JSON、程式碼與 URL 保持原樣。<br>Opt-in local output conversion; preserve JSON, code and URLs. | `output_locale`<br>discord_bot.py, output.py |
| `OUTPUT_TERMS_JSON` | `{}` | 文字別名／替換的 JSON；BOT_NAME 會自動受到保護。<br>JSON literal aliases/replacements; BOT_NAME is protected automatically. | `output_terms`<br>output.py |
| `PROSE_CLEANUP_ENABLED` | `false` | 啟用本機文章格式整理。<br>Enable local prose cleanup. | `prose_cleanup_enabled`<br>output.py |
| `COLLAPSE_EMOJI_JSON` | `[]` | 要合併重複的表情符號 JSON 清單。<br>JSON list of emoji whose repetitions are collapsed. | `collapse_emoji`<br>output.py |
| `REMOVE_EMOJI_JSON` | `[]` | 要移除的表情符號 JSON 清單。<br>JSON list of emoji to remove. | `remove_emoji`<br>output.py |
| `DISCORD_TABLE_FORMAT` | `false` | 使用適合 Discord 的表格輸出格式。<br>Use Discord-oriented table output formatting. | `discord_table_format`<br>discord_bot.py |

### 進階能力 / Features

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `EXTRA_ENABLED` | `true` | 搜尋、網址讀取、附件與 YouTube 的總開關。<br>Master switch for search, public links, attachments and YouTube. | `extra_enabled`<br>discord_bot.py, onemin.py, providers.py, runtime.py |
| `SEARCH_ENABLED` | `true` | 允許使用搜尋能力；仍受服務商與模型支援限制。<br>Allow search, subject to provider and model support. | `search_enabled`<br>onemin.py, runtime.py |
| `URL_READ_ENABLED` | `false` | 預設關閉。開啟後可明示讀公開 HTTPS 網頁。支援的 1min.AI 端點、模型和工具設定也允許提及或回覆時由模型自選。摘錄可能外送。<br>Off by default. Allows explicit public HTTPS reads and model selection on mentions or replies with an eligible 1min.AI endpoint, model and tools. Extracts may go to the model. | `url_read_enabled`<br>onemin.py, runtime.py |
| `URL_READ_MAX_LINKS` | `8` | 每次可讀取 1 至 8 個網址，預設 8 個。與網路搜尋分開設定。<br>Read 1 to 8 links per request (default 8). Independent of web search. | `url_read_max_links`<br>onemin.py, runtime.py |
| `ATTACHMENTS_ENABLED` | `true` | 允許處理附件；仍受服務商與格式支援限制。<br>Allow attachments, subject to provider and format support. | `attachments_enabled`<br>discord_bot.py, onemin.py, providers.py, runtime.py |
| `YOUTUBE_ENABLED` | `true` | 允許處理 YouTube；仍受服務商支援限制。<br>Allow YouTube processing, subject to provider support. | `youtube_enabled`<br>runtime.py |
| `JSON_ENABLED` | `true` | 允許經驗證的 JSON 輸出。<br>Allow validated JSON output. | `json_enabled`<br>onemin.py, runtime.py |
| `HISTORY_ENABLED` | `true` | 依人、頻道或串及公開範圍分開，期限到或重啟後清空，與供應商留存無關。<br>Separate by user, channel or thread and visibility. Expires or clears on restart, independent of provider retention. | `history_enabled`<br>discord_guide.py, runtime.py |
| `NATIVE_MEDIA_TYPES` | 空 / Blank | 逐模型啟用已驗證的 MIME 類型；留空＝僅文字。<br>Enable only verified per-model MIME types; empty = text only. | `native_media_types`<br>providers.py |
| `NATIVE_MEDIA_MAX_TOTAL_BYTES` | `8388608` | 原生媒體每次請求的原始總位元組：1～12582912；預設 8 MiB。<br>Native-media raw bytes per request: 1..12582912; default 8 MiB. | `native_media_max_total_bytes`<br>providers.py |
| `ONEMIN_INTERACTIVE_ENABLED` | `false` | 明確選用 1min.AI 原生 SSE／工具協定；支援依模型而異。<br>Opt in to native 1min.AI SSE/tool protocols; support varies by model. | `onemin_interactive_enabled`<br>onemin.py |
| `ONEMIN_MODEL_CHECK_ENABLED` | `false` | 註冊指令前，選用經驗證的唯讀 /models 檢查。<br>Opt in to an authenticated read-only /models check before command registration. | `onemin_model_check_enabled`<br>discord_bot.py |
| `LOCAL_TOOLS_ENABLED` | `true` | 允許本機工具。<br>Allow local tools. | `local_tools_enabled`<br>onemin.py, runtime.py |
| `AUTO_SEARCH_TOOL_ENABLED` | `true` | 允許自動搜尋工具。<br>Allow the automatic search tool. | `auto_search_tool_enabled`<br>onemin.py, runtime.py |
| `TOOL_MAX_ROUNDS` | `3` | 工具輪數 0～3；額外呼叫可能耗用 Credits。<br>Tool rounds: 0..3; extra calls may consume credits. | `tool_max_rounds`<br>onemin.py, runtime.py |
| `TOOL_MAX_CALLS` | `4` | 每輪最多 1～8 次工具呼叫。<br>Maximum tool calls per round: 1..8. | `tool_max_calls`<br>onemin.py |
| `ONEMIN_RATE_LIMIT_PER_MINUTE` | `50` | 1min.AI 保守速率上限：每分鐘 1～50 次。<br>Conservative 1min.AI rate limit: 1..50 requests per minute. | `onemin_rate_limit_per_minute`<br>onemin.py |
| `ONEMIN_SEARCH_SITES` | `5` | 1min.AI 搜尋網站數上限：1～5。<br>1min.AI searched-site limit: 1..5. | `onemin_search_sites`<br>onemin.py |
| `ONEMIN_SEARCH_MAX_WORDS` | `2000` | 1min.AI 搜尋字數上限：100～2000。<br>1min.AI search-word limit: 100..2000. | `onemin_search_max_words`<br>onemin.py |
| `ONEMIN_TIMEOUT_SECONDS` | `125` | 1min.AI 請求逾時秒數。<br>1min.AI request timeout in seconds. | `onemin_timeout_seconds`<br>onemin.py |

### 部署 / Deployment

| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |
| --- | --- | --- | --- |
| `INSTALL_EXTRAS` | `none` | Docker Compose 設為 all 時，加入選用的 Bedrock／Vertex SDK 相依套件。<br>Set to all in Docker Compose to include optional Bedrock/Vertex SDK dependencies. | `compose.yaml` → `Dockerfile` |
