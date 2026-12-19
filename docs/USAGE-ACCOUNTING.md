# Persistent API accounting

## Usage

In the configured Discord channel, `/COMMAND_GROUP usage` retains the existing personal question-attempt count; the configured bot Owner can also see the existing service total. `/COMMAND_GROUP usage_stats days:1|7|30 export:false|true detailed:false|true` is Owner-only and ephemeral; use the actual slash command group configured for the bot. Enter the integer 1, 7 or 30 directly, or omit days for today (UTC). The default summary shows reported totals, sample counts and generation completeness; `detailed:true` adds percentile and feature statistics. Missing fields are grouped into one note; zero is shown when reported. Non-generation calls are counted separately. Export produces UTF-8 BOM `usage-daily.csv` with daily anonymous aggregate rows. No provider calls are made by reports. UTC day boundaries differ from the existing quota timezone. Accounting begins on installation; deleted logs and past quota counts are not retroactively inferred as API calls.

The summary distinguishes admitted questions, upstream API attempts (including model list and uploads), model-generation attempts and non-success/incomplete calls. Each call has a locally generated UUID, correlated to its question UUID where applicable. The count represents observed API attempts, not proof of provider billing. Interrupted processes may lose an in-flight observation; write failures are shown as a process-local warning counter. No extra retries or usage queries are introduced. Native provider-internal operations and credential refreshes are outside this ledger.

Only explicitly returned fields are accepted. Unknown is SQL NULL and blank CSV sums, not zero. Known sample counts accompany sums, averages, maximum and exact median/P90/P95 (nearest-rank percentiles), which are suppressed if any known detail for the selected period was removed. The daily CSV provides all grouping dimensions and per-metric sample counts/sums/max; the detailed text report lists the largest 20 groups. Metrics from different providers can have different semantics; cache and reasoning may be subsets; never add them again to totals. No estimated token or credit values. OpenRouter `usage.cost` is recorded separately in USD. 1min.AI's Unified endpoint has no verified per-request token/credit field in the published example; explicitly returned standard usage objects are supported, otherwise unknown. `teamUser.usedCredit` is cumulative account usage and is not a request charge. No conversion of Credits to Tokens. Account credit comparisons require separate controlled observations. Provider/model labels are configured identifiers, not resolved billing SKUs. A successful upstream HTTP response is not a guarantee of valid final model content.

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

Run the normal repository regression suite plus `python tests/benchmark_usage.py` with the project import path configured. The benchmark creates a temporary SQLite database, seeds synthetic legacy quota, inserts 120000 synthetic calls, checks detail cap and sum, checks expiry with aggregate preservation and reopens the DB. It makes no network/API calls. Linux RSS and address-space limit are not equivalent to container cgroup measurement. Real gateway, live provider payloads, and the actual deployment host require separate acceptance.

Cloudflare `@cf/<organization>/<model>` identifiers are accepted by the bounded model-label filter. Previously redacted rows are preserved without inferring their original model. Provider errors use fixed diagnostic categories and HTTP statuses; unknown causes remain unknown. The UI locale affects display only, never the accounting schema or CSV column layout. To keep spreadsheet imports safe, model IDs starting with `@` receive a single leading apostrophe in CSV cells; the SQLite and Discord model ID is unchanged. Existing rows and column keys remain compatible.
