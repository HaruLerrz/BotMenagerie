# Configuration and local testing / 設定與本機測試

[77 欄與六指令對照 / Generated reference](OPERATOR-REFERENCE.md) · [出廠、試跑與日常 / Daily settings](#daily) · [提問實例](#ask-zh) · [Ask examples](#ask-en)

[GUI, TUI and CLI](SETUP-PROMPT.md) share **77 fields** in this checkout, including the Docker build setting and two public link controls. Use the [v0.3.2 quickstart](QUICKSTART.en.md) for a fresh profile.

從 v0.3.1 更新時，沿用原本的設定、角色與用量帳本。請[並存安裝](WINDOWS-UPDATE.md#protect)，不要重新初始化。設定欄位由 80 減為 77，先前自動整理回覆與表情符號的三項設定已停用。既有設定檔可保留舊行。切回 v0.3.1 時舊值可能再次生效，請先用舊環境執行 `check`。

The three retired cleanup options can remain in the profile. A rollback to v0.3.1 may reactivate old values. Run `check` with that environment before restarting.

此版原始碼的共用精靈有 77 欄。`UI_LOCALE` 控制桌面與 Bot 介面，預設 `zh-TW`，可選 `en`。終端導引使用英文。模型回覆的 OpenCC 轉換由 `OUTPUT_LOCALE` 另行設定，預設 `none`。

The package template and `.env.example` contain the field catalog. Keep your own `.env` private and preserve it when changing environments. All defaults below are for the generic framework. Values beyond a validated range fail startup rather than silently changing behavior.

<a id="daily"></a>
## 從首次試跑到日常群組 / From a first trial to daily use

v0.3.2 的 `ask` 只認 `public`。`public=False` 限本人，`public=True` 公開，省略依 `PUBLIC_DEFAULT`（出廠公開）。舊 `private=True` 僅供辨認 v0.2.0。換版、切回後，獲准連線時[逐伺服器確認同步](WINDOWS-UPDATE.md#sync)，重開表單，不符先取消。

Only `public` controls `ask` visibility. `public=False` restricts Discord display. `public=True` posts to the channel. Omission follows `PUBLIC_DEFAULT` (factory public). Recheck sync on each server after any authorized switch, reopen the form and cancel on a mismatch. Providers may still receive input.

**先決定誰能問，再決定誰能看到答案，最後核對哪些內容會送出。** `GUILDS_JSON` 限定伺服器、頻道與人員。`public=False` 只限制 Discord 顯示，供應商仍可能收到問題、角色指示、引用、歷史或附件。首次試跑用獨立私人文字頻道、擁有者本人與測試 Bot，明填 `allow_members=false`。先保留現有授權，不要將一般成員設成可用來測試公開顯示。

下表是 **v0.3.2** 的手動選項，沒有自動套用或啟動。出廠值供查閱，首次欄是刻意收緊的練習設定。日常欄每列獨立選用。先保存舊值和備份，改一項、用精靈驗證、儲存，再以 `botmenagerie check` 核對啟動環境。只有獲准上線後才重啟並核對該伺服器的 `help` 與 `about`。若不符，改回該列先前的值並重啟。異常計費或外送請先停機。不要將表格整批匯入。

| 欄位 | 出廠 | 首次 | 日常選項 | 條件、影響、核對與切回 |
| --- | --- | --- | --- | --- |
| `PUBLIC_DEFAULT` | `true` | `false` | `true` | `ask` 省略 `public` 才採用。看選項描述。`public=False` 僅本人，`public=True` 在頻道。想預設私下回答就改回 `false`。 |
| `ABOUT_PUBLIC` | `false` | `false` | `true` | 先確認服務商與模型名稱可揭露。`about` 會公布兩者及功能，改回 `false` 即僅本人。 |
| `MESSAGE_CONTENT_INTENT` | `false` | `false` | 視需要 `true` | 直接標註 Bot 不需要此開關。明確標註它的受管理身分組或未提及的回覆，需在 Portal 及本機都開啟。看 `help`，不用就兩處關閉。 |
| `REPLY_TO_BOT_ENABLED` | `true` | `false` | `true` | 未提及時需上一列、真人新文字及能核實回覆的是本 Bot。只附檔不觸發。一般回覆及提及都在頻道顯示。關閉此欄即不接未提及回覆。 |
| `REPLY_CONTEXT_ENABLED` | `true` | `false` | `true` | 確認同頻道雙方可讀歷史，最多引用一則文字，可能外送，無法讀取他人原文時請貼上。不取引用附件。看 `help`，停用可避免夾帶引文。 |
| `THREADS_ENABLED` | `true` | `false` | `true` | 只延用授權父頻道，另查串內發文、讀取、私人資格及鎖定狀態。看 `about`，停用回到原頻道。 |
| `WRONG_CHANNEL_HINT_ENABLED` | `true` | `false` | `true` | 僅能看見且可發文的目的地才提示。先查政策與 `WRONG_CHANNEL_HINT_COOLDOWN_SECONDS`，依伺服器、來源與人分開。關閉即停一般提醒。 |
| `HISTORY_ENABLED` | `true` | `false` | `true` | 看 `help` 的期限。公開與私人分開，各人各頻道／串獨立。重啟、到期或 `reset` 會清除本機對話。關閉後新提問無記憶。 |
| `TIMEZONE` | `UTC` | `UTC` | `Asia/Taipei` | 查 `usage`。台北午夜為前一日 UTC 16 時。統計固定 UTC，改回 UTC 前核對跨日用量。 |
| `USER_DAILY_LIMIT` | `0` | `3` | 先留 `3` | 查個人 `usage`。按預算另調，可改回 3。0 取消該本機限制。 |
| `GROUP_DAILY_LIMIT` | `0` | `3` | 先留 `3` | 擁有者查全服務次數。先設總預算，超出預期就停機核帳。0 取消該本機限制。 |
| `OUTPUT_LOCALE` | `none` | `none` | 可選 `zh-TW` | 以合成中文、網址與程式碼核對本機轉換。改回 `none`。介面與草稿語言另用 `UI_LOCALE`。 |
| `EXTRA_ENABLED` | `true` | `false` | 按需 `true` | 開啟前先將搜尋、附件、影片與網址四個子項都關閉，逐一核對 `about` 再選用。總開關關閉可同時停四項。 |
| `SEARCH_ENABLED` | `true` | `false` | 按需 `true` | 需總開關及搜尋適配器。查 `about`。單次 `web=off` 會停用搜尋及搜尋工具，關閉此欄可停全域搜尋。 |
| `ATTACHMENTS_ENABLED` | `true` | `false` | 按需 `true` | 查本機文字、圖片與文件三種能力。擷取文字或遠端原檔可能外送。整輪不讀寫對話記憶，追問請重新附檔。關閉即拒絕附件。 |
| `YOUTUBE_ENABLED` | `true` | `false` | 按需 `true` | 需總開關及供應商支援。查 `about`，逐字稿不保證可得。關閉此欄停用影片處理。 |
| `JSON_ENABLED` | `true` | `false` | 按需 `true` | 獨立於總開關。查 `about`，只交付驗證過的物件，必要時可能多一次整理費用。關閉可拒絕 JSON。 |
| `ONEMIN_INTERACTIVE_ENABLED` | `false` | `false` | 確認模型後可選 `true` | 需相容 1min.AI 模型。先關後兩項，看 `about` 的串流與工具狀態。關閉也會停用自選網址。 |
| `LOCAL_TOOLS_ENABLED` | `true` | `false` | 按需 `true` | 需互動模式及 `TOOL_MAX_ROUNDS>0`。時鐘和計算在本機，後續模型請求可能收費。關閉後核對工具停用。 |
| `AUTO_SEARCH_TOOL_ENABLED` | `true` | `false` | 按需 `true` | 需支援搜尋、啟用互動模式且工具輪數大於零。一般聊天中模型可選一次搜尋。關閉後 `auto` 不搜尋，仍可在支援的請求選 `web=on`。 |
| `ONEMIN_MODEL_CHECK_ENABLED` | `false` | `false` | 通常 `false` | 單獨同意後才設 `true`。同步指令前發一次已驗證身分的模型清單請求，非生成功能驗證。關閉後重啟不再檢查。 |
| `URL_READ_ENABLED` | `false` | `false` | 通常 `false` | 另行授權、確認讀取政策和預算後才與總開關一起開。看 `about` 的明示及自選兩欄。關閉此欄同時停兩者。 |

**第一次**只用無敏感資料的短文字。v0.3.2 的 `ask` 選 `public=False`、`web=off`，不附檔，不勾 `json_output` 或 `read_links`。可用功能還取決於適配器與模型。需要純明示取文時，保持互動模式關閉。切換前閱讀[網址限制](PUBLIC-LINKS.md)和[服務商差異](PROVIDERS.md)。

**容量驗證**只在[離線測試](../tests/test_daily_use.py)中依序把 `MAX_OUTPUT_TOKENS`、`MAX_CONCURRENT`、`HISTORY_TURNS`、`HISTORY_CHARS` 設成 16384、5、30、60000。通用值仍是 2048、3、20、35000。上游輸出上限可能更低，併發增加也會提高主機負擔。保留自己的 `PROVIDER`、`MODEL`、`API_KEY`、`DATA_DIR`、費用及能力限制。

**English.** Keep a single approved owner-only route. Trial settings above use private slash responses, three personal and service attempts, no history and no optional outbound features. For v0.3.2 use `public=False` and `web=off`. Access, visibility and outbound data are independent. For daily use review one row at a time. Restore the previous value to revert, save, check the process environment, then restart only when authorized. Compare `help` and `about`. Publishing `about` discloses the model and provider. Direct mentions and accepted message replies are public. For unmentioned text replies, enable the content intent in the Portal and in the file, enable replies, and ensure the original bot message can be verified. Quoting is separate. Reset clears both local scopes for that person here. It cannot erase provider records. The larger capacity example is for offline tests only.

<a id="ask-zh"></a>
## 日常提問實例

先用 `/menagerie help` 看指令和預設值，再用 `/menagerie about` 看目前的能力。指令群組依 `COMMAND_GROUP` 替換。`about` 出廠限本人，`ABOUT_PUBLIC=true` 會公開模型與供應商。表單出現某個欄位，不代表已啟用或通過真人驗證。下列選項請在 Discord 的 `/menagerie ask` 表單選取，`question` 必填。

| 想做的事 | 填法與核對方式 |
| --- | --- |
| 私下問一句 | 在 `question` 寫「幫盆栽取個名字」，選 `public=False`、`web=off`。省略 `public` 時出廠為公開，試跑設定為私人。供應商仍可能收到內容。 |
| 在頻道追問 | 選 `public=True` 或直接 @ Bot 加上問題，例如「@Bot 另取一個名字」。直接提及不需要特權意圖。若要在本 Bot 的訊息選「回覆」，只寫「再短一點」而不提及它，開啟 Discord Portal 的 Message Content Intent、本機 `MESSAGE_CONTENT_INTENT` 與 `REPLY_TO_BOT_ENABLED`。只接受能核實的同頻道回覆。引用他人的訊息請用「回覆」並 @ Bot，另需 `REPLY_CONTEXT_ENABLED` 和雙方讀取權限。 |
| 查網路資料 | 支援搜尋時選 `web=on`，看搜尋狀態並自行核對來源。可能沒有網址。預設 `auto` 只在合格的互動文字回合由模型選用搜尋工具，`off` 停搜尋，兩者都不控制影片或網頁取文。 |
| 讀指定網頁 | 把公開 HTTPS 網址放在 `question`，選 `read_links=true`、`web=off`，不附檔、不選 JSON、不混入影片。預設關閉，先看[網址限制](PUBLIC-LINKS.md)。明示取文未取得正文時不問模型，取到時最多一次。 |
| 比較兩份文字 | 用 `attachment`、`attachment2` 各選一份可分享的 TXT、Markdown、CSV 或程式碼，問題寫「哪些欄位改了？」。預設每檔上限 8 MiB、35,000 個文字字元。一般文字超限會拒絕。XLSX 可能只擷取部分儲存格。檔名與內容可能外送。圖片和文件另看[供應商限制](PROVIDERS.md)。 |
| 核對影片 | 在本次問題放一至三個 YouTube 影片網址，關閉取文。即使不讀網頁，混貼一般網址也會在受理前拒絕。逐片核對[逐字稿狀態、說明欄與原文時間碼](YOUTUBE.md)。供應商有回答仍可能沒有逐字稿。 |
| 取得物件檔 | 選 `json_output=true`，例如「用一個含 title 的物件回答」。成功時下載 `answer.json`。不交付頂層陣列、重複鍵或截斷的物件。程式不驗證欄位契約或事實。有搜尋狀態時另附 `search-sources.json`，影片狀態在訊息中，JSON 模式不要求模型選段。Bot 須能附加檔案。 |

**先核對外送。** 搜尋、取文、附件、影片需要 `EXTRA_ENABLED` 和各自開關。搜尋和影片需支援的 `onemin` 設定。供應商與模型允許時，附件、影片、明示搜尋和 JSON 可合用。取文請分開。`JSON_ENABLED`、`HISTORY_ENABLED` 各自獨立。搜尋、上傳、工具回合和格式整理都可能另計費。

**接續與清除。** 開啟記憶後，同一人在同一伺服器、頻道或討論串的普通公開對話可跨入口接續，私人對話分開。收到完整交付確認且仍有權限才寫入。單選 JSON 不會關閉記憶。帶入檔案、引文、取文或影片的回合不讀寫對話，請重新提供素材。實際搜尋的請求不帶歷史，整輪不寫回。若自己有回答進行中，先等它完成。`/menagerie reset` 清除本人在這個頻道或串的兩種本機對話，保留用量、Discord 和供應商紀錄。

**查次數與費用。** `/menagerie usage` 依 `TIMEZONE` 顯示個人及全服務當日提問次數。兩個每日上限出廠都是 0（不限），試跑各 3。每人提問冷卻預設 3 秒，跨頻道共用。錯頻提醒另計，預設 600 秒，按伺服器、來源頻道及使用者分開。受理後即使沒有正文、逾時或交付失敗，仍可能計次。擁有者用 `/menagerie usage_stats`，`days` 填 1（預設）、7 或 30 個 UTC 日，`detailed=true` 看百分位及功能，`export=true` 取匿名每日 CSV。未知 token 用量保留空值。實際費用請查供應商帳務。

<a id="ask-en"></a>
## Everyday questions

Check `/menagerie help` for defaults and `/menagerie about` for capabilities. Substitute your `COMMAND_GROUP`. Only you see `about` by default. `ABOUT_PUBLIC=true` reveals the provider and model to the channel. Visible fields do not establish support or live verification. In the `/menagerie ask` form, always fill in `question`.

| Goal | What to select and check |
| --- | --- |
| Ask privately | Enter “Name a houseplant”, select `public=False` and `web=off`. Omitting `public` follows the profile, public at the factory and private in the trial. Providers may still receive the content. |
| Continue publicly | Select `public=True` or select the bot in a direct mention, e.g. “@Bot Suggest another name”. Direct mentions need no privileged intent. To reply to this bot with just “Make it shorter” and no mention, enable Message Content Intent in the Discord Portal, `MESSAGE_CONTENT_INTENT` and `REPLY_TO_BOT_ENABLED`. The reply must be verifiable in the same channel. To quote someone else, use Reply and mention the bot. This needs `REPLY_CONTEXT_ENABLED` and read access for both parties. |
| Search | Choose `web=on` where supported. Check the search status and verify any returned sources. URLs may be absent. The default `auto` allows an eligible interactive text model to request search. `off` blocks search. Neither setting disables page or video handling. |
| Read a page | Put a public HTTPS URL in `question`. Choose `read_links=true` and `web=off`. Omit files, JSON and videos. [Page reading](PUBLIC-LINKS.md) defaults to off. Explicit reading uses at most one model request and none without readable text. |
| Compare files | Choose one shareable TXT, Markdown, CSV or code file in each of `attachment` and `attachment2`. Ask “Which columns changed?” Defaults allow 8 MiB and 35,000 text characters per file. Oversized plain text is rejected. XLSX extraction can be partial. File names and content may leave your machine. Check [media support](PROVIDERS.md) separately. |
| Check a video | Include one to three YouTube video links in the current question and leave page reading off. Mixing ordinary web links with videos fails before admission even with reading disabled. Check [transcript status, description and time links](YOUTUBE.md#english-guide) for each video. An answer cannot prove transcript access. |
| Get an object | Select `json_output=true` and ask for one object with a title field. Download `answer.json`. Top-level arrays, duplicate keys and incomplete objects are rejected. Keys are not checked against a schema and content can be wrong. Search status adds `search-sources.json`. Video status appears separately. JSON mode skips model quote proposals. The bot needs Attach Files permission. |

**Check outbound features first.** Search, page reading, attachments and videos need `EXTRA_ENABLED` and their individual switches. Search and video need compatible `onemin` settings. Combine supported files, videos, explicit search and JSON where allowed. Keep page reads separate. `JSON_ENABLED` and `HISTORY_ENABLED` work independently. Search, uploads, tool rounds and formatting can add charges.

**Continue or clear.** With history on, ordinary public chat for one person in one server and channel or thread can continue across entry points. Private history stays separate. A turn is saved only after confirmed delivery with access still valid. JSON alone does not disable history. Turns with files, quoted text, page reads or videos skip history in both directions. Supply the material again. Actual search requests omit chat history and the turn stays out of memory. Wait for your current answer to finish. `/menagerie reset` clears both local chats for you here. Usage, Discord and provider records remain.

**Check counts and costs.** `/menagerie usage` shows personal and service-wide attempts for the day in `TIMEZONE`. Both daily limits default to 0 (unlimited), with 3 each for the trial. The default cooldown is 3 seconds per user across channels. Wrong-channel hints have a separate 600-second default per server, source channel and user. No readable text, timeout or failed delivery can still cost an attempt after admission. Owners can use `/menagerie usage_stats` with `days` set to 1 (default), 7 or 30 UTC days. Choose `detailed=true` for percentiles and features or `export=true` for anonymous daily CSV. Missing token counts are unknown. Check actual charges with the provider.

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

每個伺服器分別設定權限。精靈新增時預選不開放，手寫 `GUILDS_JSON` 省略 `allow_members` 時預設開放成員，`allowed_role_id=0` 不限角色。限擁有者請明填 `allow_members=false`。擁有者免角色限制，仍須符合頻道政策與權限。

Each guild has independent access settings. Omitting `allow_members` allows members by default. `allowed_role_id=0` removes the role restriction. Set `allow_members=false` for owner-only use. The owner bypasses role checks but still needs an authorised route and channel access. If separate routes already exist, inspect `botmenagerie migrate-guilds` and verify equivalent permissions before considering `--apply`. Example using synthetic IDs:

```dotenv
GUILDS_JSON='[{"guild_id":111,"mode":"single","channel_ids":[222],"allow_members":false,"allowed_role_id":0}]'
BOT_NAME=Starling
COMMAND_GROUP=star
WRONG_CHANNEL_HINT_TEMPLATE="{bot_name} 在 {channel} 等你！"
```

同一人於 A 頻道觸發提示後，B 頻道仍可收到指引；同頻道內受各自的 CD 限制。Slash 提示為私人訊息，不使用公開 CD；兩者都不呼叫 AI、不計入本機提問數。額外伺服器不會透露其他伺服器的頻道。`BOT_NAME` 是正式自稱，角色 Prompt 應與它一致；任意模型生成文字仍無法保證永遠遵從名稱指令。固定文案可依範本本地化，不需要修改程式。

Thread access requires a genuine SDK thread, cached parent in the same guild, both parties' View Channel and Send Messages in Threads permissions, and the bot's Read Message History. Private membership must be locally known or Manage Threads granted; unknown membership denies access. Archived/locked threads are denied and receive no public hint. `THREADS_ENABLED=false` disables AI in threads; usable wrong-channel threads may still receive the independently configured local hint. The bot never explicitly joins or unarchives threads; cached permission checks are not atomic with Discord sends.

討論串沿用指定上級頻道及該伺服器的角色／擁有者授權，記憶、reset 與提醒 CD 仍使用實際串 ID；私人串成員資格不明時拒絕，封存或鎖定串不發公開提醒。關閉討論串 AI 後，可用的錯誤頻道串仍遵循獨立的提醒設定。

Reply context requires both parties' View Channel and Read Message History, matching message/guild/channel IDs, a non-ephemeral explicit reply (not a forward), and at most one 5-second fetch if unresolved. Discord may redact referenced text without Message Content Intent. Quoted text is bounded to 2,000 characters (JSON block <= 2,400), treated as untrusted data and kept separate from the question. When quoted material is included, the entire turn skips chat history, local tools and automatic search. If the bot cannot verify readable text from another author, it asks for the original locally, even when a new link is present. A verified reply to this bot may supply fresh links.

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
| `DISCORD_TABLE_FORMAT` | `false` | Convert ordinary pipe tables to readable lists; retain literal code and attachment fallback |

Example settings for a fictional bot name and its spelling variants

```dotenv
BOT_NAME=小葉
UI_LOCALE=zh-TW
OUTPUT_LOCALE=zh-TW
OUTPUT_TERMS_JSON='{"小叶":"小葉","葉子":"葉子"}'
DISCORD_TABLE_FORMAT=true
```

串流預覽、完整回答及一般記憶沿用相同的語系與明示詞語設定。系統保留重複字句、標點、表情與換行。Discord 的表格排版和分段不會回寫記憶。舊環境檔中的停用欄位可留在原處，升級、整理或還原後仍會忽略。無須刪除既有記憶或編輯舊值。

Output conversion runs locally. The optional `zh-TW` mode requires OpenCC and converts Chinese orthography. Previews, answers and new history use the same language and explicit term settings. Repeated words, punctuation, emoji and line breaks are preserved. Fenced and inline code, URLs, Discord entities and protected terms stay literal. JSON mode bypasses conversion and table formatting. Discord layout does not change history. Long content can be delivered as a full text attachment.

Old profiles can keep retired settings in place. The program ignores them after upgrades, reorganization and backup restoration. Existing history needs no changes.

## Advanced provider behavior / 進階供應商行為

影片證據可由管理員指定 `YOUTUBE_EVIDENCE_DIR`。公開說明查詢預設關閉，需同時設定 `YOUTUBE_PUBLIC_METADATA=true` 和 `YOUTUBE_DATA_API_KEY`。這些為程序環境選項，使用前請確認資料外送、授權及配額。[來源契約](YOUTUBE.md)

Optional [video evidence settings](YOUTUBE.md#english-guide) are process environment variables outside the wizard. Do not place exports or keys in the repository. The bot never downloads captions.

[Public link reading / 公開網址讀取](PUBLIC-LINKS.md) requires both `EXTRA_ENABLED=true` and `URL_READ_ENABLED=true`. The default is off. Set the limit to 1–8 targets (default 8). Each batch permits 2 concurrent reads and 12 seconds including queueing and redirects. The per-page limits are 1 MiB and 1,800 excerpt characters. The explicit `ask` flag is `read_links=true`. See [provider gates](PROVIDERS.md) for restricted automatic selection.

網址讀取與供應商搜尋分開。`web=off` 只停用搜尋。要禁止讀取，保留 `URL_READ_ENABLED=false`。設定變更需重啟服務。

`EXTRA_ENABLED`, `SEARCH_ENABLED`, `ATTACHMENTS_ENABLED`, `YOUTUBE_ENABLED`, `JSON_ENABLED` and `HISTORY_ENABLED` control existing capabilities, additionally limited by the provider. The default is `ONEMIN_INTERACTIVE_ENABLED=false`. Enable it only for a compatible 1min.AI model. Set `LOCAL_TOOLS_ENABLED=false` to disable the calculator and clock. With `AUTO_SEARCH_TOOL_ENABLED=false` or zero tool rounds, `web=auto` cannot search. Eligible interactive text requests can use one model-requested Unified search. The wording of a question never forces a search. Remote media and YouTube requests use Unified without a search unless `web=on` is explicitly selected and allowed. `web=off` disables web search for the turn. YouTube handling has its own switch.

帶附件、引用、取文或影片時不提供本機工具。`auto` 不自動搜尋，`off` 關閉搜尋。`on` 須由當輪使用者明選、管理員允許且供應商支援。取文與強制搜尋互斥。這些素材以及實際搜尋的問答都不寫入本機記憶。追問請重新提供素材。

Files, quoted material, page reads and videos cannot enable the clock, calculator or automatic search. For supported combinations, use `web=on` explicitly. Page reading rejects forced search. Resupply the material on a later turn.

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

In JSON mode, 1min.AI Unified or a completed interactive text round with tools offered may add one [formatting call](PROVIDERS.md) for an invalid object. Native JSON failure, incomplete output or refusal is not retried. Reported token counts may cover only stages with provider usage metadata, never a billing estimate. The model receives the current service capabilities and route as application-supplied facts.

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
python -m pip install --only-binary=:all: "pip>=26.3.1"
python -m pip install -e '.[test]'
python -m pytest -q
python -m compileall -q src tests
```

To refresh the generated reference run `python tests/test_operator_reference.py --write`. Running it without `--write` checks for drift.

The tests use synthetic settings, mock HTTP responses, temporary SQLite databases and simulated Discord events. If discord.py is installed, a no-network registration test also checks the real command schema. No Discord gateway or paid provider calls are needed. `python -m pytest -q -rs` shows skipped tests.

Use local verification. The repository workflow is manual only. Do not dispatch it for offline acceptance. See the [versioned evidence and limits](READINESS-2026-12-19.md).

With both Message Content Intent switches enabled, the bot also accepts explicit mentions of its own managed role in the current guild. Other roles are not triggers; this does not grant access.


## Persistent API accounting

Use `/menagerie usage_stats` as owner for 1, 7 or 30 UTC days, with optional `detailed=true` for percentiles and feature groups or `export=true` for aggregate CSV. Replace `menagerie` if you changed `COMMAND_GROUP`. [Accounting and retention](USAGE-ACCOUNTING.md) are separate from the daily quota.
