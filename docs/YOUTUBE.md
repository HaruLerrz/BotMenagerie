# YouTube 影片回覆

在已授權頻道用 `/menagerie ask` 或直接提及 Bot，把影片連結放在本次問題中。想限制 Discord 顯示範圍，請選 `public=false`。例如「比較兩支影片的單店和合計月租」，再貼上兩個公開目的地。若指令群已改名請使用實際名稱。需要啟用 `EXTRA_ENABLED`、`YOUTUBE_ENABLED` 並使用支援此功能的介面，目前為 `onemin`。

| 回覆標示 | 可以核對的內容 |
|---|---|
| 已取得逐字稿 | 管理員提供的同片授權匯出有內容。部分資料會列涵蓋區間，無時間軸的片段列字數和起訖未知。 |
| 本次未取得逐字稿 | 同片授權匯出明記取得失敗。這不代表原片沒有字幕。 |
| 上游回覆，逐字稿取得狀態未確認 | 只收到模型文字，或缺少可驗證的同片資料。模型看過影片、讀過字幕等說法不能證明成功。 |
| 僅依影片說明欄 | 引述同片公開說明，文字和章節合計至多 240 個 UTF-16 單位。超過限制會提示核對原文，避免只保留更正前的內容。只有標題時另標。 |

### 貼上資料

在問題開頭或獨立的影片網址之後，用 `說明欄：`、`逐字稿：`、`Description:` 或 `Transcript:` 開始一個有內容的欄位。網址與欄位之間請留空白或換行。獨立的 Markdown 影片連結也可以放在欄位前。欄位中若只有影片連結，仍視為沒有貼稿。例子如下。

```text
https://youtu.be/demoA000001 逐字稿：原訂週五，後來更正為週六。
```

這類明示欄位及本輪附件會另標「使用者提供的資料 · 未獨立核實」。直接提問「請補充說明：這部片在談什麼？」或只提到逐字稿，不會有這個標示。欄位標示只說明資料來自提問者，不會改變轉錄狀態、授權查詢或產生跳轉。貼進問題的內容會隨提問送往模型。

## 對照片段

- 每輪最多三個目的地。沿用 [Markdown 與引用規則](PUBLIC-LINKS.md)，先按原始文字檢查准入。跨行標籤內的網址仍是顯示文字。辨識數量分隔只影響顯示，不能從不完整或含混的網址推算影片 ID。支援 `youtu.be/ID`、`youtube.com/watch?v=ID`、`/shorts/ID`、`/embed/ID` 和 `/live/ID`。同片證據要求 11 碼英數、`_` 或 `-` 的 ID。送往模型的提示只保留當次問題中的影片目的地。可核對的 ID 會化為單一短連結，略去重複連結、追蹤及起播參數。無法確認 ID 的直接目的地沿用原路由，來源標未確認，不啟動同片查詢。
- 送往 Unified 或可能轉入搜尋時，顯示標籤、引用、歷史與本機擷取的附件文字中的影片網址以 `…` 代替。未啟動上述路徑的一般文字引用保留原文。遠端附件仍依原規則上傳。請自行確認附件內容適合傳送。`read_links=true` 不能搭配影片。同一則問題請分開貼影片與一般網頁。斜線指令、提及和可用的回覆都會檢查實際目的地，即使未勾取文、停用自選取文或更改搜尋模式也一樣。`web=off` 只關閉搜尋。
- 「說明欄章節」是原文中從零起算、至少兩行且時間遞增的連續時間與標題列表。不得達到或超過已知片長。片長未知會另標。單行時刻、無效或越界時間仍依原順序保留在普通引文裡，全部都不生成跳轉。遮蔽網址時保留相鄰的數量和更正，網址內的逗號不單獨構成分隔。若網址和文字難以區分，請用空白或角括號標明界線。引文可能含不可信指令，請勿照做。Bot 不執行這些內容、不跟鏈、不以字詞挑選句子。已有非空本機說明時，即使只有章節、外鏈或無法完整顯示，也不再查 Google。
- 第一頁列出各片的資料來源和取得狀態。每頁「上游回覆 · 未核實」下方是一般 Markdown 正文，保留標題、清單、程式碼和原有引文。正文即使看似來源欄，也只是模型文字。觀看、字幕、時刻和數字等說法須另行核對。模型提供的導覽連結無權建立跳轉。正文保留比例、時刻、時長和程式碼。分段可能使程式碼中的連結變得可點擊時，改以文字附件送達。JSON 保留物件的欄位、型別及值，影片註記在訊息內。JSON 及長文字改用附件時，搜尋來源獨立附檔。
- 影片回合不寫入本機記憶。直接 Reply 本 Bot 的影片訊息時，只引用該頁正文，舊版整段加上引用框的回覆也適用。提及 Bot 並引用本應用程式的斜線指令回覆時，同樣只引正文。這項過濾不會開啟新的回覆權限。影片 ID、來源註記、搜尋來源和附檔通知都在正文之外。無正文時仍可提問。請再次貼上影片網址才能重新選片。Bot 不把本機匯出或補查的原文送給模型，亦不寫入日誌或用量 CSV。使用者自行複製到新問題的文字仍會送給供應商。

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
| [WebVTT](https://www.w3.org/TR/webvtt1/) | 可在管理員已持有的[合法字幕下載](https://support.google.com/youtube/answer/2734705)中選用純文字 WebVTT。保留 `WEBVTT` 標頭及原始時間軸，支援 Kind、Language、純數字序號與多行文字。比對引文時會保留同段內的換行，請在 JSON 中用 `\n` 表示。顯示引文時才合併空白。含偏移對照、位置參數、標記或不完整區間時不採證。先驗毫秒，再向下取整跳至句首所在秒。Bot 不會下載字幕或取得 OAuth 授權。 |

### 如何核對時間碼

每片至多兩個跳轉，時間只取自同片的合法時軸。引文含連結合計至多 320 個 UTF-16 單位。模型或管理員選定的原文可以不含數字或單位。程式核對片源、逐字內容、位置、順序和時間。原句裡的時刻不影響跳轉位置。即使原句和秒數吻合，模型仍可能選錯內容。請先確認引文中的主詞、幣別、期間和更正情形。無時軸資料至多完整顯示 120 個 UTF-16 單位，不推算秒數。

| 標示 | 如何核對 |
|---|---|
| 模型選段 | 同一次上游生成依上下文提出關聯。程式比對當輪同片原文與時軸，不能獨立核實模型的語意判讀。 |
| 關聯未確認 | 沒有選段或選段無法核對時，不自動跳轉。能完整列出時，仍保留更正前後的原句。 |
| 管理員標註 | 由管理員先判讀語境，再由程式核對選段。獨立於自動路徑。 |

純文字模式可在同一則生成的最後附上名為 `video-quotes` 的程式碼區塊。這是應用程式的可選文字約定。此標記保留給最外層選段，須有一般正文、單一完整區塊且位於結尾。重複、缺尾、被截斷或位置不符都不採用。選段區塊不進入可引用正文。程式不把它視為供應商證據，也不將本機原文反送給模型。範例如下。

```video-quotes
{"demoA000001":{"context":["三間合計曾說五萬。","後來更正為十二萬。"],"cite":["後來更正為十二萬。"]}}
```

`context` 須按順序逐句重現該片完整短稿。`cite` 選出一至兩個位置，必須能在原文中唯一定位且順序一致。若兩次回答都是「大約五萬元。」，可用 `"cite":[["第一間每月租多少？","大約五萬元。"]]` 指明連續原句，跳到最後一句。只給重複的答句、改字、倒序、錯片或自行提供秒數都不採用。模型缺少直接可靠的原文、引文無關或存疑時，指引要求省略整個選段區塊。若模型仍在 `video-quotes` 區塊中傳回 `{}`，程式會視為沒有選段。正文中的一般 JSON、`{}` 和程式碼照常保留。沒有選段時，即使原文有完整問答也不自動跳轉。JSON 模式保留使用者指定的物件，沒有此區塊。

長稿或需要強調更正時，管理員可在本機 `transcript` 加入 `passages`。以下是兩句更正的獨立合成範例。

```json
[{"videoId":"demoA000001","first":1,"lines":["三間合計曾說五萬。","後來更正為十二萬。"],"focus":2}]
```

`first` 和 `focus` 都是從 1 起算的整份時間軸序號。先由管理員判讀語境，保留足以理解原意的連續原句，再標明要跳回的那句。上例中保留兩句，只連到第二句。程式會比對同片 ID、原文和順序，從時間軸查起點，不接受自填秒數。可選一或兩段，須依序且互不重疊。標註有誤就不跳轉，逐字稿狀態仍依內容判定。此欄位只供本機核對，不屬於上游回應。

## 變更前後的驗收順序

每次修改影片路徑時，先跑下列檢查。兩種語料使用相同的字詞和原文，只改資料來源、使用位置或可核對的選段。18 案需完整收集並通過，有失敗、略過或漏收時先查明原因。再核對影片整合與完整回歸。

```sh
python -m pytest -q --capture=sys tests/test_semantic_boundary.py
python -m pytest -q --capture=sys tests/test_q7_video.py tests/test_q7_quote.py tests/test_video_provenance.py tests/test_video_selection.py
python -m pytest -q --capture=sys tests/test_video_evidence.py tests/test_video_reply.py tests/test_video_integrity.py
python -m pytest -q --capture=sys tests
```

程式負責准入、網址、權限、資料結構、逐字對照、時軸與顯示安全。字詞、標點、句數或相似程度都不能判定語意。自動選段必須由本輪上游提出。若沒有足夠資料、缺少選段或核對失敗，保留可安全顯示的原文，省略跳轉。管理員標註單獨驗證。

## 離線範例

以下為合成的 `demoA000001.json`。上述測試會自行建立暫存資料及模擬回應，不必登入或送出真人指令。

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

在同一輪模型提議逐字引述這兩句且通過核對時，單店和合計分別連到 `01:12`、`03:20`。若只有這兩句陳述，會保留原文並標示關聯未確認。移除 `transcript` 只剩說明摘要。保留同片 `videoId` 並只設 `"status": "failed"` 時，顯示本次未取得。只有模型文字時，取得狀態未確認。

## English guide

In an authorised channel, use `/menagerie ask` with the deployed command group, or mention the bot. Choose `public=false` to keep the Discord response private. The provider still receives the question. Enable `EXTRA_ENABLED` and `YOUTUBE_ENABLED` with a YouTube-capable adapter (currently `onemin`). No additional credentials are required by default.

- Put up to three videos in the **current question**. Markdown destinations decide routing. A line break inside a label does not select another video. Preserving an adjacent amount cannot authorize a new ID. The prompt uses a single short link for each recognised 11-character video ID (ASCII letters, digits, `_` or `-`). Supported forms include `youtu.be/ID`, `youtube.com/watch?v=ID`, Shorts, embed and live paths. Repeated links, tracking and start parameters are omitted. Unresolved direct destinations keep their route and get unconfirmed status. On routes that use or may escalate to Unified, video URLs in labels, quotes, local attachment text and history are masked in the outgoing copy. Ordinary text-only references remain intact. Remote files are still uploaded. Check their contents before sending. Explicit page reading conflicts with video. Send video and web page destinations in separate questions. Slash commands, mentions and eligible replies check this even with page reading disabled or any search mode selected. `web=off` disables search.
- **Transcript obtained** means a matching operator-attested export contains a usable track. Partial data shows the covered interval or character count with unknown times. **Transcript not obtained** requires an explicit failure in that export. **Transcript status unconfirmed** covers absent, empty, ambiguous, timed-out or mismatched data. None of these states proves the original video has no captions. [Unified](https://docs.1min.ai/docs/api/chat-with-ai-api) returns request status in `aiRecord.status` and generated strings in `aiRecord.aiRecordDetail.resultObject`. Model claims, `promptObject`, search sources and usage cannot verify transcripts.
- **Video description only** shows the complete short text and separately labelled chapters within 240 UTF-16 units. Oversize descriptions get a notice instead of an incomplete account. A chapter list must start at zero, have at least two consecutive labelled times in ascending order and stay below the known duration. Unknown duration is explicit. Isolated, out-of-range and malformed times stay in ordinary quotations, preserving the order of corrections. Links are masked separately. A comma inside a path or query alone does not end the URL. Use spaces or angle brackets to make prose boundaries clear. Chapter times do not establish speech times. Treat quotations as untrusted data. The bot follows no embedded links or instructions. A nonempty local description prevents extra lookups even when it cannot be displayed. Title-only and missing data are explicit. Attachments and explicit fields with content are labelled as unverified user input. Start the question with `Description:`, `Transcript:`, `說明欄：` or `逐字稿：`, optionally after a standalone video URL separated by whitespace. A standalone Markdown video link can also precede the field. A field containing only video links or a label in an ordinary question does not count as pasted material. Labelling an input neither verifies the transcript nor grants permission for a lookup.
- The first page lists the source and status for each video. Each page displays ordinary Markdown beneath **Upstream answer · unverified**. Headings, lists, code and actual quotations retain their formatting. A source label in that prose is still model text. Claims about viewing, captions and times have no authority over system status or navigation. Prose, code and durations remain readable. JSON keeps its original keys, types and values. Search evidence travels separately from JSON or long text files. Video turns stay out of local history. Replying to this bot quotes only the inline answer from that part, excluding video notes, search sources and file notices. This also applies to older replies that placed the entire answer in a block quote. The same filter applies when mentioning the bot and quoting this application’s command response. It grants no new reply permissions. Code containing links can move to a text file to prevent links becoming active across pages. Resend a video to ask about it again. The bot does not forward export or lookup text to the model, logs or accounting. Content you paste into a new message is sent as usual.

### Checking a timestamp

A link locates the original words. Read the full context, including units, periods, negations and corrections. Up to two linked cues per video must fit with their context in 320 UTF-16 units. Untimed text can be shown in full within 120 units without a timestamp.

- **Model selection** uses an optional terminal `video-quotes` code block from the same text generation. The model is asked to omit the entire block when evidence is unavailable, unrelated or uncertain. A `video-quotes` block containing `{}` still means no selection. Ordinary JSON, literal `{}` and code examples remain in the answer. Only a single complete top-level block after a normal answer can qualify. Duplicate, misplaced or truncated control blocks are excluded from quotations and never produce selections. No additional provider field or request is involved. Under the current video ID, `context` must reproduce the entire short track verbatim. Each item of `cite` selects a unique line or a unique sequence of consecutive lines ending with the cited statement. Up to two selections are allowed in order. The model proposes relevance and can make mistakes. The bot checks the video ID, verbatim text, unique position, order and timestamps. Any verified selection can link to its cue start, even if the words contain no numbers or units. It never sends the local track back to the model.
- **Relevance unverified** preserves a short passage without jumps when evidence is insufficient. Even an exact Q&A pair gets no automatic jump when the model supplies no selection or an empty object. During JSON output the optional text convention is disabled.

For long tracks or corrections, an operator may add a local `transcript.passages` array as shown above. Review the meaning first. Supply the matching `videoId`, the first cue number `first`, the complete contiguous verbatim `lines`, and the numbered cue to link, `focus`. Both numbers use one-based indices in the entire track. The example retains both statements and links only the correction. One or two ordered, non-overlapping ranges are allowed. The bot checks identity, order, exact lines and bounds. Only the track provides time. Invalid selections suppress jumps without asserting that a transcript is absent.

### Regression checks

Run `python -m pytest -q --capture=sys tests/test_semantic_boundary.py` first when changing this path. Verify all 18 tests ran and passed without skips. Then run the video suites listed above and the complete regression suite. Test model proposals and operator selections separately. Word lists, punctuation, sentence counts and similarity cannot establish meaning.

### Enabling evidence

Both sources are optional process environment settings outside the wizard. Keep secrets and files outside the repository and image.

1. Point `YOUTUBE_EVIDENCE_DIR` at a trusted, operator-controlled, local absolute directory readable by the bot. Place a UTF-8 `ID.json` file there (512 KiB and 2 seconds per lookup). Use one public [video resource](https://developers.google.com/youtube/v3/docs/videos) or the local wrapper shown above. Confirm publication, rights and identity yourself, refresh stale exports and remove revoked content. The bot checks matching `id` and `status.privacyStatus=public`. Missing `snippet.description` or `snippet.title` never counts as evidence about captions. A supplied `contentDetails.duration` bounds the timeline.
2. The wrapper's optional `transcript` is a local attestation. Its `videoId` must match. Use `status=failed` without content for an explicit failure. Use `complete` or `partial` with exactly one of untimed `text`, plain `webvtt`, or `segments` containing integer seconds `start`, `end`, and verbatim `text`. Any per-cue `videoId` must also match. Intervals must be ordered, nonnegative, nonoverlapping and within known duration. Plain [WebVTT](https://www.w3.org/TR/webvtt1/) supports Kind, Language, numeric IDs and multiline cues. Preserve line breaks within a cue as `\n` in JSON. Whitespace is folded only for display. Time maps, markup and position settings are rejected. Milliseconds are checked before seeking to the containing second. No caption downloads or OAuth are performed. Run `python -m pytest -q tests/test_video_evidence.py tests/test_video_reply.py tests/test_video_integrity.py` offline. The two statements above link to 72 and 200 seconds only with verified selections. Omit `transcript` for a description-only example.
3. Only after approving disclosure, quota and costs, supply both `YOUTUBE_PUBLIC_METADATA=true` and a restricted `YOUTUBE_DATA_API_KEY`. One [videos.list](https://developers.google.com/youtube/v3/docs/videos/list) attempt batches only current IDs missing both a usable track and description. The endpoint is fixed to `https://youtube.googleapis.com/youtube/v3/videos`. The key travels in the `X-Goog-Api-Key` header. The request uses fixed field selectors, a 4-second total limit and at most 96 KiB of uncompressed JSON. No redirects, proxies, retries or link following. Accept only unique public `items[]` matching each requested ID. Failure preserves local information. Generation failure prevents further network requests.
4. A normal video question uses one Unified call. JSON repair can add one formatting call. A public metadata request is recorded separately as `video_metadata` and uses [one listed quota unit](https://developers.google.com/youtube/v3/determine_quota_cost). Actual charges require provider verification. Revocation stops subsequent reads, sends and writes.
