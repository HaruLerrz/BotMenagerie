# YouTube 影片回覆

在已授權頻道用 `/menagerie ask` 或直接提及 Bot，把影片連結放在本次問題中。想限制 Discord 顯示範圍，請選 `public=false`。例如「比較兩支影片的單店和合計月租」，再貼上兩個公開目的地。若指令群已改名請使用實際名稱。需要啟用 `EXTRA_ENABLED`、`YOUTUBE_ENABLED` 並使用支援此功能的介面，目前為 `onemin`。

| 回覆標示 | 可以核對的內容 |
|---|---|
| 已取得逐字稿 | 管理員提供的同片授權匯出有內容。部分資料會列涵蓋區間，無時間軸的片段列字數和起訖未知。 |
| 本次未取得逐字稿 | 同片授權匯出明記取得失敗。這不代表原片沒有字幕。 |
| 上游回覆，逐字稿取得狀態未確認 | 只收到模型文字，或缺少可驗證的同片資料。模型看過影片、讀過字幕等說法不能證明成功。 |
| 僅依影片說明欄 | 擷取公開說明中至多兩句可用文字，上限 120 個 UTF-16 單位。章節另標。只有標題時會說明限制，資料不足可貼上 `說明欄：…` 或 `逐字稿：…`。 |

## 對照片段

- 每輪最多三個目的地。沿用 [Markdown 與引用規則](PUBLIC-LINKS.md)，只取本次問題的實際目的地。支援 `youtu.be/ID`、`youtube.com/watch?v=ID`、`/shorts/ID`、`/embed/ID` 和 `/live/ID`。讀取證據限英數、`_`、`-` 共 11 碼的 ID。重複 ID 合併，無法判定時只顯示未確認。顯示標籤、引用、附件、歷史、搜尋來源、巢狀網址及起播參數都不能新增證據目標。
- `read_links=true` 不能搭配影片。開啟自選取文時，提及或回覆混入網頁和影片會先拒絕。斜線提問未勾選取文時仍沿用影片路由，不讀一般網頁。`web=off` 關閉搜尋，影片和選用的同片說明查詢另有開關。
- 每片最多兩個跳轉，連回有數字與單位的原句。短問答按原順序一起顯示，例如「第一間每月租多少？」與「三間加起來每月租多少？」的回答即使都是「大約五萬元」，也各自保留前一句。程式不把任何一個金額指定為模型結論，不自行補主詞、不裁決否定或更正。連結只用原句起點。章節只顯示說明欄標示的時間，不能證明發言時間。
- 模型回答另列為「上游回覆 · 未核實」。程式過濾常見的轉錄自述、觀看宣稱、外鏈和推測時間，仍須核對其餘文字。附檔或明標為說明／逐字稿的文字另註為使用者提供。影片回合不寫入本機對話記憶。JSON 仍為物件，影片註記在訊息內，搜尋來源在獨立附件。影片 JSON 內明確的時間碼或轉錄自述欄位可能變為 `null`，字串內的相同聲明會清除。系統不把匯出或查詢內容放進模型提示、日誌或用量 CSV。

## 可選資料來源

預設無須新金鑰，不會查詢 Google。只有經授權的管理員可以設定下列程序環境變數。這些值不屬於設定精靈的欄位。不要把憑證、匯出檔或私人資料放進程式庫、映像或對話。

1. **本機匯出**。將 `YOUTUBE_EVIDENCE_DIR` 設成受信任、僅管理員可寫、Bot 唯讀的本機絕對目錄。每支影片在根層對應一個 `ID.json`，UTF-8，每檔上限 512 KiB，讀取時限 2 秒。可直接放一筆 [YouTube video resource](https://developers.google.com/youtube/v3/docs/videos)，或使用下方本機封裝。只放獲准公開且仍有效的內容，定期更新並移除撤回的授權。若用容器，另經核准後才以唯讀方式掛載外部目錄。
2. **公開說明補充**。確認資料外送、配額和費用獲准後，才可同時注入 `YOUTUBE_PUBLIC_METADATA=true` 和限用 YouTube Data API v3 的 `YOUTUBE_DATA_API_KEY`。只為沒有可信轉錄且缺少可用說明的本輪 ID 合併一次 [videos.list](https://developers.google.com/youtube/v3/docs/videos/list) 請求。固定 HTTPS 端點 `youtube.googleapis.com/youtube/v3/videos`，只送影片 ID 和固定欄位參數，金鑰放在 [X-Goog-Api-Key](https://docs.cloud.google.com/docs/authentication/api-keys-best-practices) 標頭。最長 4 秒，JSON 上限 96 KiB，不用環境代理、不接受壓縮、不重試、不跟隨轉址或說明中的連結。失敗時保留可用的本機資料與未確認原因。
3. **計量與權限**。受理一次純影片提問，正常只用一次 Unified。JSON 格式整理最多再一次。Google 查詢在用量中另記為 `video_metadata`，屬其他 API 嘗試。[配額表](https://developers.google.com/youtube/v3/determine_quota_cost)列每次 videos.list 為 1 單位。實際帳務須向供應商核對。撤權後停止後續讀取、外送和寫入。模型失敗時只顯示本機可用的證據和錯誤，不再查詢 Google。

## 欄位契約

| 來源 | 判定方式 |
|---|---|
| [1min.AI Unified](https://docs.1min.ai/docs/api/chat-with-ai-api) | `aiRecord.status` 是請求狀態，`aiRecord.aiRecordDetail.resultObject` 是生成字串陣列。缺少、空白或格式錯誤沿用服務錯誤處理。`promptObject`、搜尋資料、HTTP 成功和用量都不能證明有逐字稿。 |
| YouTube | 本機 `video` 或線上 `items[]` 必須有相同 `id` 並且 `status.privacyStatus` 是 `public`。線上同一 ID 必須唯一。`snippet.description` 和 `snippet.title` 可各自缺少。本機 `contentDetails.duration` 可提供 ISO 8601 片長，供檢查區間。`contentDetails.caption` 不證明本次取得。 |
| 本機 `transcript` | 這是管理員核對過影片與授權後建立的本機欄位。`videoId` 必須同片，`status` 為 `failed` 時不得夾帶內容，`complete` 或 `partial` 需擇一提供非空 `text`、`webvtt` 或 `segments`。缺欄、衝突、錯片或空資料一律未確認。 |
| 本機時間軸 | `segments[]` 的 `start`、`end` 為整數秒，`text` 是該段原句，若另含 `videoId` 需再次相符。區間從零起算、依序、不重疊，結束須晚於起點且不超過已知片長。`text` 單獨出現時無時間軸。 |
| [WebVTT](https://www.w3.org/TR/webvtt1/) | 可在管理員已持有的[合法字幕下載](https://support.google.com/youtube/answer/2734705)中選用純文字 WebVTT。保留 `WEBVTT` 標頭及原始時間軸，支援 Kind、Language、純數字序號與多行文字。含偏移對照、位置參數、標記或不完整區間時不採證。先驗毫秒，再向下取整跳至句首所在秒。Bot 不會下載字幕或取得 OAuth 授權。 |

### 如何核對時間碼

預設只引述能完整放下的多句片段，包含前後問答、幣別、時期、否定和更正。程式只核對影片、原文、數字與單位的寫法及時間範圍，語意需要讀者對照原文。每片引文連同跳轉以 320 個 UTF-16 單位為限。孤立回答、過長片段、未能核對的時間軸或含指令與外鏈的段落不自動加連結。無時軸原文若能整段安全顯示且不超過 120 個 UTF-16 單位，會直接列出，不推算秒數。

長稿、單句或需要強調更正時，管理員可在本機 `transcript` 加入 `passages`。以下是兩句更正的獨立合成範例。

```json
[{"videoId":"demoA000001","first":1,"lines":["三間合計曾說五萬。","後來更正為十二萬。"],"focus":2}]
```

`first` 和 `focus` 都是從 1 起算的整份時間軸序號。先由管理員判讀語境，保留足以理解原意的連續原句，再標明要跳回的那句。上例中保留兩句，只連到第二句。程式會比對同片 ID、原文和順序，從時間軸查起點，不接受自填秒數。可選一或兩段，須依序且互不重疊。標註有誤就不跳轉，逐字稿狀態仍依內容判定。此欄位只供本機核對，不屬於上游回應。

## 離線範例

以下為合成的 `demoA000001.json`。執行 `python -m pytest -q tests/test_video_evidence.py tests/test_video_reply.py`，測試會自行建立暫存資料及模擬回應，不必登入或送出真人指令。

```json
{
  "video": {
    "id": "demoA000001",
    "status": {"privacyStatus": "public"},
    "snippet": {"description": "本集說明租金和人事成本。"},
    "contentDetails": {"duration": "PT5M"}
  },
  "transcript": {
    "videoId": "demoA000001",
    "status": "partial",
    "webvtt": "WEBVTT\n\n01:12.000 --> 01:18.000\n單店月租 5 萬\n\n03:20.000 --> 03:28.000\n三店合計月租 12 萬"
  }
}
```

兩筆跳轉分別為 `01:12` 和 `03:20`。移除整段 `transcript` 後，只剩標為「僅依影片說明欄」的成本摘要。保留同片 `videoId` 並只設 `"status": "failed"` 時，顯示本次未取得。只有模型文字時，取得狀態未確認。

## English guide

In an authorised channel, use `/menagerie ask` with the deployed command group, or mention the bot. Choose `public=false` to keep the Discord response private. The provider still receives the question. Enable `EXTRA_ENABLED` and `YOUTUBE_ENABLED` with a YouTube-capable adapter (currently `onemin`). No additional credentials are required by default.

- Include up to three videos in the current question. The bot uses actual Markdown destinations and deduplicates video IDs. Supported forms include `youtu.be/ID`, `youtube.com/watch?v=ID`, Shorts, embed and live paths. Lookups require an 11-character ID containing ASCII letters, digits, `_` or `-`. Unresolved destinations get an unconfirmed status. Quoted text, old messages, search results, attachments, labels and nested links cannot supply IDs. Explicit page reading conflicts with video. Automatic page selection rejects mixed links before use. The slash command without page reading retains its video route. `web=off` disables search. Video processing and the optional description lookup have separate controls.
- **Transcript obtained** means a matching operator-attested export contains a usable track. Partial data shows the covered interval or character count with unknown times. **Transcript not obtained** requires an explicit failure in that export. **Transcript status unconfirmed** covers absent, empty, ambiguous, timed-out or mismatched data. None of these states proves the original video has no captions. [Unified](https://docs.1min.ai/docs/api/chat-with-ai-api) returns request status in `aiRecord.status` and generated strings in `aiRecord.aiRecordDetail.resultObject`. Model claims, `promptObject`, search sources and usage cannot verify transcripts.
- **Video description only** quotes up to two useful sentences (120 UTF-16 units). Chapters are labelled separately. Title-only and missing data are explicit. You can supply material prefixed with `Description:` or `Transcript:`. These and attachments are labelled as unverified user material. A maximum of two short numeric quotations can link to their own cue starts. Preserve the subject, unit, period and currency when comparing them. URL offsets, model times and chapter labels never establish speech time.
- Upstream prose remains unverified. The video route screens common viewing claims, captions claims, model links and timestamps. Check the remaining analysis independently. JSON stays an object. Recognised timing or transcript fields may become `null` and claims in strings may be removed. Read video notes in the message and search evidence in its separate file. Video turns do not enter local history. The bot does not forward export text to the model or add that text to logs or accounting.

### Checking a timestamp

A link locates the original words. The bot keeps a short exchange together, even when identical amounts follow different questions. It does not assign subjects to isolated amounts or decide which claim survives a correction. Read the entire exchange, including denials. Automatic quotation requires multiple cues, one or two numeric lines with units, and a full passage within 320 UTF-16 units including links. Untrusted links, commands, invalid timing or oversize passages suppress jumps. An untimed text of at most 120 UTF-16 units can be shown in full when safe, without a timestamp.

For long tracks, self-contained single cues or corrections, an operator may add a local `transcript.passages` array as shown above. Review the meaning first. Supply the matching `videoId`, the first cue number `first`, the complete contiguous verbatim `lines`, and the numbered cue to link, `focus`. Both numbers use one-based indices in the entire track. The example retains both statements and links only the correction. One or two ordered, non-overlapping ranges are allowed. The bot checks identity, order, exact lines, units and bounds. Only the track provides time. Invalid selections suppress jumps without asserting that a transcript is absent.

### Enabling evidence

Both sources are optional process environment settings outside the wizard. Keep secrets and files outside the repository and image.

1. Point `YOUTUBE_EVIDENCE_DIR` at a trusted, operator-controlled, local absolute directory readable by the bot. Place a UTF-8 `ID.json` file there (512 KiB and 2 seconds per lookup). Use one public [video resource](https://developers.google.com/youtube/v3/docs/videos) or the local wrapper shown above. Confirm publication, rights and identity yourself, refresh stale exports and remove revoked content. The bot checks matching `id` and `status.privacyStatus=public`. Missing `snippet.description` or `snippet.title` never counts as evidence about captions. A supplied `contentDetails.duration` bounds the timeline.
2. The wrapper's optional `transcript` is a local attestation. Its `videoId` must match. Use `status=failed` without content for an explicit failure. Use `complete` or `partial` with exactly one of untimed `text`, plain `webvtt`, or `segments` containing integer seconds `start`, `end`, and verbatim `text`. Any per-cue `videoId` must also match. Intervals must be ordered, nonnegative, nonoverlapping and within known duration. Plain [WebVTT](https://www.w3.org/TR/webvtt1/) supports Kind, Language, numeric IDs and multiline cues. Time maps, markup and position settings are rejected. Milliseconds are checked before seeking to the containing second. No caption downloads or OAuth are performed. Run `python -m pytest -q tests/test_video_evidence.py tests/test_video_reply.py` offline. The example above links to 72 and 200 seconds. Omit `transcript` for a description-only example.
3. Only after approving disclosure, quota and costs, supply both `YOUTUBE_PUBLIC_METADATA=true` and a restricted `YOUTUBE_DATA_API_KEY`. One [videos.list](https://developers.google.com/youtube/v3/docs/videos/list) attempt batches only current IDs missing both a usable track and description. The endpoint is fixed to `https://youtube.googleapis.com/youtube/v3/videos`. The key travels in the `X-Goog-Api-Key` header. The request uses fixed field selectors, a 4-second total limit and at most 96 KiB of uncompressed JSON. No redirects, proxies, retries or link following. Accept only unique public `items[]` matching each requested ID. Failure preserves local information. Generation failure prevents further network requests.
4. A normal video question uses one Unified call. JSON repair can add one formatting call. A public metadata request is recorded separately as `video_metadata` and uses [one listed quota unit](https://developers.google.com/youtube/v3/determine_quota_cost). Actual charges require provider verification. Revocation stops subsequent reads, sends and writes.
