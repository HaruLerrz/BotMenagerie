# Persistent API accounting

## Usage

[影片回覆](YOUTUBE.md)每輪純影片提問照常計一次 Unified。模型建議引句不新增請求，文字量可能改變。只要本機已有非空說明，即使超出顯示限制也不補查。用量明細的 `youtube / videos.list / video_metadata` 專記選用的 Google 查詢，一次最多三個影片 ID。這是其他 API 嘗試，不增加模型生成或提問次數。若查詢時撤權，不再寫入該筆紀錄。影片回合不寫入本機記憶。

An admitted video question normally uses one Unified generation. JSON repair can add one formatting attempt. A quote proposal uses the same generation and can change token counts. Local exports use no API quota. Even an oversized nonempty description prevents another lookup. The optional `video_metadata` attempt is counted separately from generation and carries no reported token or billing amount. Revocation stops subsequent writes, so interrupted requests can be absent from accounting.

In the configured Discord channel, `/COMMAND_GROUP usage` retains the existing personal question-attempt count; the configured bot Owner can also see the existing service total. `/COMMAND_GROUP usage_stats days:1|7|30 export:false|true detailed:false|true` is Owner-only and ephemeral; use the actual slash command group configured for the bot. Enter the integer 1, 7 or 30 directly, or omit days for today (UTC). The default summary shows reported totals, sample counts and generation completeness; `detailed:true` adds percentile and feature statistics. Missing fields are grouped into one note; zero is shown when reported. Non-generation calls are counted separately. Export produces UTF-8 BOM `usage-daily.csv` with daily anonymous aggregate rows. No provider calls are made by reports. Question quotas reset at midnight in **TIMEZONE**. Accounting uses UTC midnight. These coincide with TIMEZONE=UTC. With Asia/Taipei the local counter rolls over at 16:00 UTC, eight hours before the UTC report changes day. Accounting begins on installation; deleted logs and past quota counts are not retroactively inferred as API calls.

For one admitted 1min.AI text question with no uploads, local tool rounds or JSON repair, `web=on` sends one Unified request. In `web=auto`, an eligible model can answer in one text request or request a search, adding one Unified call. Each upload, extra tool round and JSON repair request also counts separately. A search request does not establish that sources were found or that a specific amount was billed.

使用 1min.AI 時，一次提問只占一次本機配額。若不含上傳、本機工具後續回合與 JSON 整理，`web=on` 直接送出一次 Unified 請求。允許模型選用搜尋時，`web=auto` 先送一次文字請求，模型有效呼叫搜尋工具才再送一次 Unified 請求。每次實際送出都分別記帳。是否找到來源、實際費用多少，需另看供應商資料。

The summary distinguishes admitted questions, upstream API attempts (including model list and uploads), model-generation attempts and non-success/incomplete calls. Each call has a locally generated UUID, correlated to its question UUID where applicable. The count represents observed API attempts, not proof of provider billing. Interrupted processes may lose an in-flight observation; write failures are shown as a process-local warning counter. No extra retries or usage queries are introduced. Native provider-internal operations and credential refreshes are outside this ledger.

Only explicitly returned fields are accepted. Unknown is SQL NULL and blank CSV sums, not zero. Known sample counts accompany sums, averages, maximum and exact median/P90/P95 (nearest-rank percentiles), which are suppressed if any known detail for the selected period was removed. The daily CSV provides all grouping dimensions and per-metric sample counts/sums/max; the detailed text report lists the largest 20 groups. Metrics from different providers can have different semantics; cache and reasoning may be subsets; never add them again to totals. No estimated token or credit values. OpenRouter `usage.cost` is recorded separately in USD. 1min.AI's Unified endpoint has no verified per-request token/credit field in the published example; explicitly returned standard usage objects are supported, otherwise unknown. `teamUser.usedCredit` is cumulative account usage and is not a request charge. No conversion of Credits to Tokens. Account credit comparisons require separate controlled observations. Provider/model labels are configured identifiers, not resolved billing SKUs. A successful upstream HTTP response is not a guarantee of valid final model content.

`CONTEXT_MAX_CHARS` covers the final instructions and conversation text, including JSON, route or media guidance, retained turns, quoted text and local file extracts. Earlier turns are trimmed in pairs. For 1min.AI, additional checks apply to serialized input. Interactive payloads including tools allow up to 200,000 characters. Link selection checks the encoded user input, the encoded messages against the context limit and the full payload against 100,000 characters. Follow-up requests are checked when results become available. A local refusal at that point keeps the original question and any calls already made.

Before reserving a question or starting cooldown, the 1min.AI adapter checks the first request it can build locally. The Unified prompt limit is 100,000 characters including instructions, the current question, file labels and JSON escaping. Two files within their individual limits can still exceed this total. Shorten the question or split the files. Resetting a chat cannot make more space in a file turn. A failure after an upload, model request or page read has started still counts as one question.

Attached text files, code files, spreadsheets, images, remote documents, quoted messages, page reads and videos are turn-local. Pasting text directly into an ordinary question follows the usual chat policy. Their questions and answers bypass ordinary history. Search requests also omit history, including a search following an ordinary model turn. Merely offering search leaves the normal history policy in place. An actual search excludes the exchange even when no metadata comes back. A search and its initial chat count as one admitted question but separate upstream calls. Supplying the same file again starts a new question.

## 本機次數與記憶

- 每人及全服務次數在設定的時區午夜重置。上限各自設為 0 表示該項不限次。`usage_stats` 的統計日固定使用 UTC，與預設時區相同。台北午夜是前一日 16:00 UTC。
- 同一人同時只能處理一次提問。全服務併發已滿、仍在冷卻、無權限、附件驗證失敗都不預扣。通過檢查且保留名額後，就算撤權、上游拒絕、沒有可用正文，本機仍計一次提問。上傳、模型及整理請求各自記錄，供應商速率與帳單獨立。
- `CONTEXT_MAX_CHARS` 計入最終指示和對話文字，包含 JSON、路由或媒體指示、保留的前文、引用和本機附件摘錄。空間不足時會從最早的一問一答開始成對裁切。
- 1min.AI 互動請求含工具欄位，序列化後最多 200,000 字。連結選擇會依序檢查編碼後的使用者輸入、訊息和整份請求，分別套用合併上限、上下文上限和 100,000 字上限。取得結果後才知道大小的後續請求會再檢查，拒絕時保留原提問及已發生的呼叫紀錄。
- 1min.AI 會在保留名額和開始冷卻前先檢查可在本機組好的首輪請求。Unified 提示上限為 100,000 字，包含角色指示、本輪提問、檔名標記與 JSON 跳脫字元。各檔都合格仍可能超限，請縮短問題或分批提交附件。附件回合本來就不帶前文，`reset` 不會增加空間。
- 公開提問與一般訊息共用同一人、同伺服器、同實際頻道或討論串的記憶。私人提問獨立。`reset` 只清本人當前位置的兩種記憶，進行中的提問須先結束。到期、超過容量、停用或重啟皆可能沒有前文。
- 文字、程式碼、XLSX、圖片、遠端文件、引用、網頁取文和影片都只用於本輪。這些回合不讀舊對話，也不把問題、素材、摘要或回答寫入記憶。追問時請再附檔、重新引用或提供連結。一般聊天原有的記憶仍在。直接貼入一般問題的文字按普通對話處理。
- 一般聊天可在允許時先帶上下文，單純提供搜尋選項不影響記憶。若模型在看過前文後選擇搜尋，後續搜尋只用當輪問題，不帶聊天歷史或從前文產生的工具資料。已送出搜尋就不回存這輪，即使缺少來源也一樣。這個流程算一次本機提問，聊天和搜尋分別記錄上游請求。
- 這些回合不存入本機對話記憶。已送出的訊息、SQLite 用量及供應商留存不受影響。重新提供附件、引用或連結會另計新提問。
- 匿名 CSV 僅供擁有者取得。空白表示未回報，數字 0 表示已回報為零。配額表另存使用者 ID，請保護資料庫與備份。

## Link reading and usage / 網址讀取與用量

[Public link reading](PUBLIC-LINKS.md) counts one admitted question even when no body is available. With `read_links=true`, expect zero model requests without text and at most one with text. Eligible automatic selection can use one request to decide and one more to answer. An unsupported automatic route returns a local hint before quota reservation. Page downloads are separate from provider API accounting. Do not infer spending from question counts or HTTP success.

本機提問次數、供應商請求與實際扣費要分開看。通過配額檢查後，即使無正文也會計一次提問。網頁下載不列入模型 API 次數。模型未回報的用量保持未知。

## Configuration

Optional environment settings (existing installations need no edits):

| Variable | Default | Range |
|---|---:|---|
| `USAGE_DETAIL_DAYS` | 30 | 1–90 |
| `USAGE_DAILY_DAYS` | 365 | detail days–730 |
| `USAGE_MAX_DETAIL_ROWS` | 100000 | 100–250000 |

## Persistence and recovery

Uses the existing quota SQLite database/volume, with four additive tables (`meter_calls`, `meter_daily`, `meter_questions`, `meter_meta`) and a day index. Existing quota rows and schema are retained. Each raw call and aggregate change commit in one transaction; eviction is permitted only after this transaction has included its aggregate. Duplicate retained UUIDs are ignored; no external replay/import is supported. Each request's observation is finalized at most once. Bounded cleanup once per UTC day (on startup/first use), 5000-row expiry batches, 100000 detail rows by default, separate 100000 daily-group and question-group safety caps. Detail cap evicts oldest aggregated rows; on daily/group cap the new write is rejected and counted as a write failure. Failed accounting never intentionally blocks chat; the short SQLite busy timeout is 50 ms. The once-daily maintenance is bounded but synchronous; timings depend on disk and load. SQL reporting is bounded by a 4-second SQLite execution budget, single report at a time, CSV maximum 6 MiB. Separate report reader for persistent DB. WAL on local volumes with automatic checkpoint every 256 pages and a soft 4 MiB journal size limit, small SQLite page cache; WAL can grow during active readers. Expired pages are reused, not automatically vacuumed; physical files can remain at high-water size. Do not delete WAL/SHM files manually. No extra daemon, external database, or paid dependency.

No chat text, prompts, answers, attachment content, user IDs, provider record IDs, keys, or private URLs are stored in new tables. CSV includes only daily statistics and allowlisted scalar metadata; no correlation UUIDs. Existing quota table retains its existing access policy. Use an SQLite online backup before updating (not a raw live file copy). Roll back code/image without dropping tables or restoring stale quotas; preserve the snapshot for disaster recovery. Only restore a DB with the service stopped and explicit operator approval.

## Offline verification

Run the normal repository regression suite plus `python tests/benchmark_usage.py` with the project import path configured. The benchmark creates a temporary SQLite database, seeds synthetic legacy quota, inserts 120000 synthetic calls, checks detail cap and sum, checks expiry with aggregate preservation and reopens the DB. It makes no network/API calls. The same database assertions run on Windows, with peak RSS reported as null. Linux RSS and address-space limits do not measure container cgroups. Real gateway, live provider payloads, and the actual deployment host require separate acceptance.

Cloudflare `@cf/<organization>/<model>` identifiers are accepted by the bounded model-label filter. Previously redacted rows are preserved without inferring their original model. Provider errors use fixed diagnostic categories and HTTP statuses; unknown causes remain unknown. The UI locale affects display only, never the accounting schema or CSV column layout. To keep spreadsheet imports safe, model IDs starting with `@` receive a single leading apostrophe in CSV cells; the SQLite and Discord model ID is unchanged. Existing rows and column keys remain compatible.
