# Public links · 公開網址讀取

## 何時會讀取

預設關閉。管理員可在設定精靈的 GUI 或 TUI 編輯 `URL_READ_ENABLED` 和 `URL_READ_MAX_LINKS`，也可以在本機設定檔中修改。上限為 1 至 8，預設 8。檔案缺少這兩欄時，讀取功能仍會關閉。開啟需要同時設定 `EXTRA_ENABLED=true` 和 `URL_READ_ENABLED=true`。儲存後，讓執行中的 Bot 重新載入設定才會生效。

在設定檔所在目錄，可用以下命令檢查與預覽。最後一行從標準輸入讀取新值，例如輸入 `2`。預覽成功後，加上 `--apply` 再執行即可儲存。

```sh
python -m botmenagerie.setup_wizard list
python -m botmenagerie.setup_wizard check
python -m botmenagerie.setup_wizard set --key URL_READ_MAX_LINKS --stdin-value
```

### 如何指定目標

- **明示讀取**。在 `ask` 勾選 `read_links=true`，只處理這次問題裡的網址。要指定其中一頁，請只貼該頁。這條路徑不請模型選網址。未勾選時，斜線指令沿用一般提問流程。
- **由模型選擇**。在支援的設定下標註 Bot，或直接回覆 Bot，明確說「請讀取第二個網址」並附上公開 HTTPS 連結。回覆 Bot 時可以加上自己的新網址。要引用其他人的連結，請在同頻道回覆該名真人的訊息並標註 Bot。需要開啟 `REPLY_CONTEXT_ENABLED`，雙方也必須仍能檢視頻道與讀取歷史訊息。Bot、Webhook、系統訊息、被截斷的最後一段網址和舊對話都不會提供讀取目標。無標註的回覆另需 `MESSAGE_CONTENT_INTENT`、Discord 對應權限與 `REPLY_TO_BOT_ENABLED`。
- 裸網址和下一個行內連結之間請留空格。行內連結只讀括號內的目的地。標籤裡顯示的網址不會成為目標。邊界不清楚，或同時包含影片和網頁時，請分開提問。斜線指令、提及和合格回覆都會在受理前檢查本次問題的全部目的地。未勾取文、關閉取文或變更搜尋模式也一樣。混貼時不讀頁、不上傳、不生成、不計次、不新增冷卻或記憶。只有原先可選讀的引用才納入取文檢查。
- 當次問題優先，其後才是允許的引用。依首次出現順序去重並編號，只納入設定上限內的候選。模型只可選一次，不能新增網址或跟隨頁內連結。模型應略過單純貼網址、否定、轉述、例句、附條件、延後或意思不明的要求。**語意可能誤判**。如需完全由使用者控制，可保持 `ONEMIN_INTERACTIVE_ENABLED=false`，這也會停用該供應商的一般互動工具。
- 提及或合法回覆時，本次只貼 YouTube 影片網址會依影片設定處理，不會啟動網頁選擇器。引用中的網址無法主動觸發影片解讀。另有一般網頁要讀，請分開提問。
- 模型未選取、設定不支援或回傳格式錯誤時，請查看本機提示。需要讀取時另行使用 `read_links=true`。只有網址取文要求與附件、JSON、強制搜尋及 YouTube 分開。支援的普通提問可組合這四種功能。`web=off` 關閉搜尋及搜尋工具，影片和取文仍依各自設定運作。
- 看不到正文時會逐項說明，不會要求模型猜測投影片內容。需要分析完整文件時，可另開一次提問，附上有權分享的 PDF，前提是已啟用附件且模型支援該格式。

### 怎麼看讀取結果

每個編號沿用提問時的順序。成功時先看文字來源和是否因字數截斷，再看模型的回答。**未截斷也可能缺段落**，例如頁面有分頁或只有部分文字可見。網站列出的簡介、標題或分享頁都不能證明已取得正文。

- 讀取器先檢查 HTTP 授權、密碼欄位、受限容器，以及轉址後當頁的非免費宣告。它也核對同頁 JSON-LD 的主實體和組成部分。像 `_:part` 這樣的空白節點識別碼只用來連結文件內的宣告，不能單獨證明文章公開，也不會觸發網路查詢。若網站拒絕存取，或獨立提示、遮擋元件和正文的關係不明，會回報 `access_denied`，不提供正文。此狀態也包括無法確認是否公開的頁面，不能據此認定需要付費。
- 讀取器依網頁結構判斷，不從用詞猜測權限。一般頁首帳戶按鈕不會擋住獨立文章。引文、程式碼、翻譯表及「不需要登入」等教學例句可照常保留。只有標題和未聲明公開的結構化文章時，或不同區塊對正文歸屬有衝突時，可能會保守停讀。
- 若頁面有文字型 `noscript` 後備內容，讀取器只採用可確認的可見靜態文章。缺少這類正文時回報 `requires_js`，不提供摘錄。一般警示或段落無法單獨證明頁面需要執行腳本。
- 本機優先採用頁面中可辨識的 JSON-LD 文章正文，再找文章區、主要內容區或一般可見文字。需要登入、訂閱或執行 JavaScript 才能取得的內容不會另行抓取。
- 每個回應最多 1 MiB（1,048,576 位元組），每頁摘錄含標題最多 1,800 字元。8 頁合計上限為 14,400 字元，另計問題、狀態和格式。每批最多同時讀取 2 頁，排隊和重新導向共用 12 秒。
- 本機取得的摘錄可能送給模型供應商。讀取結果與供應商的搜尋能力分開，無法取得正文時請以逐項狀態為準。

### 模型請求與費用

| 路徑 | 此次模型請求數 |
| --- | ---: |
| 明示讀取，未取得正文 | 0 |
| 明示讀取，取得正文 | 最多 1 |
| 自動選取不受支援 | 0 |
| 模型未選取，或選取後沒有正文 | 1 |
| 模型選取且取得正文 | 最多 2 |

表中只計入網址流程。權限、長度或頻率限制可能提早中止。通過本機配額檢查後，一題只扣一次提問額度，即使未取得正文。每次送出的模型請求另行計入用量，包括失敗嘗試。缺少用量時無從推算總費用，請以供應商帳單為準。讀取功能關閉時，不會提供此工具。一般聊天、搜尋和附件各按原有規則處理，訊息仍可能送往模型。

### 供應商能力與驗證範圍

| `PROVIDER` | 明示讀取 | 模型選擇 |
| --- | --- | --- |
| `onemin` | 一般文字請求 | 僅內建端點 `https://api.1min.ai/openai/v1`、`MODEL=qwen3.7-flash`、`ONEMIN_INTERACTIVE_ENABLED=true` 且 `TOOL_MAX_ROUNDS` 大於 0 |
| `openai`、`azure`、`openai_compatible`、`openrouter`、`deepseek`、`groq`、`ollama`、`lmstudio` | 相容文字請求 | 未啟用 |
| `anthropic`、`gemini`、`vertex`、`bedrock` | 各自的原生文字請求 | 未啟用 |

以上皆需先開啟網址讀取，並正確設定對應的[文字供應商](PROVIDERS.md)。`LOCAL_TOOLS_ENABLED` 和 `AUTO_SEARCH_TOOL_ENABLED` 不決定網址選取能力。`about` 會分別列出明示與自動功能。13 種設定都以離線合成測試核對程式邊界。[先前六案例](https://github.com/HaruLerrz/BotMenagerie/pull/15#issuecomment-7858930511)另驗證特定 1min.AI 模型的真實請求。該批次使用模擬 Discord，早於取文更新。其他端點、最新版本的真人操作、普遍語意準確率和實扣費用仍待確認。

## Public link reading

Enable both `EXTRA_ENABLED=true` and `URL_READ_ENABLED=true`, save and restart. The reader defaults to off. `URL_READ_MAX_LINKS` accepts 1–8 and defaults to 8. With `ask` and `read_links=true`, put the public HTTPS targets in the question itself. All configured text adapters can use this explicit route. It uses zero model requests without readable text and at most one otherwise.

Leave a space between a plain URL and the next inline link. Only the destination of an inline link can be read. A URL shown in its label is ignored. If the boundary is ambiguous, ask separately. Slash commands, mentions and eligible replies reject a question containing both video and ordinary page destinations, even beyond the page limit, with reading off or in any search mode. This check reads no pages and causes no uploads, generation, quota use, cooldown or history entry. Only quotes already eligible for page selection participate in that selection check.

When your mention or eligible reply contains only YouTube links, video settings apply without a page selector. Quoted text alone cannot trigger video processing. Ask about ordinary pages separately.

Only the built-in `onemin` endpoint with `qwen3.7-flash`, interactive mode enabled and at least one tool round can offer automatic selection. A current mention or reply with eligible URLs can use one model call to select or decline, plus at most one tool-free answer when there is text. Intent recognition can be wrong. Keep interactive mode off to require explicit reads. Unknown configurations get a local hint. Page reading is separate from files, JSON, forced search and YouTube. Supported ordinary requests may combine those features. `web=off` disables search and its tool. It leaves page reading and YouTube controls unchanged. A missing quote from another author cannot be bypassed by adding a new URL. All configurations have offline coverage. The [earlier live cases](https://github.com/HaruLerrz/BotMenagerie/pull/15#issuecomment-7858930511) used one 1min.AI preset with simulated Discord before the extraction update. Live Discord **page reading**, other models, general intent accuracy and charges remain unverified. The [release text trial](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) did not test URLs.

| Status | Meaning and next step |
| --- | --- |
| `html`, `text` | The local reader reports the source and length clipping for each excerpt. Even an unclipped excerpt can be incomplete. |
| `canva_page_only`, `metadata_only`, `requires_js`, `empty` | No verified document body. A Canva share page cannot establish which slides are available. Export to PDF and use a supported attachment instead. |
| `blocked`, `blocked_redirect`, `access_denied` | The destination was restricted, access was refused or public access could not be confirmed. Do not supply credentials. |
| `redirect_loop`, `too_many_redirects` | Try the final public page directly. |
| `rate_limited`, `http_error`, `unavailable` | Rate limit, upstream error or unsuccessful connection. Retry later if appropriate. |
| `unsupported_content`, `unsupported_response`, `invalid_response`, `too_large` | Unsupported type, encoding, response or size. Use an authorized attachment if supported. |

## Boundaries

- Public DNS names and HTTPS port 443 only. The connector checks all returned DNS answers and the connected TLS peer before sending the HTTP request. Each redirect is checked again. IP literals, mixed private/public answers, embedded credentials, recognized login paths and credential parameters are rejected. No environment proxies, stored cookies, JavaScript, linked subresources or automatic crawling.
- Each response is limited to 1 MiB (1,048,576 bytes) of uncompressed HTML, XHTML or plain text. A batch allows two simultaneous reads and 12 seconds including queueing and up to four redirects per link. Shorter per-hop timeouts still apply.
- The reader checks HTTP access, password fields, restricted containers and the final page’s declarations after redirects. It checks main entities and parts within the existing JSON-LD without fetching identifiers. A blank node ID such as `_:part` links declarations in the document. It cannot establish public access by itself. An explicit restriction or an unresolved conflict between a notice, an overlay and the body returns `access_denied` with no excerpt. This status alone does not establish that a site charges for access.
- The reader uses page structure to decide access. An account button in a site header does not block an independent public article. Quotes, code, translation tables and examples such as “No login is required” remain readable. A title paired only with structured text whose public access is unconfirmed, or conflicting claims to the article body, can stop a read.
- A textual `noscript` fallback limits extraction to a visible static article. Without one, the reader returns `requires_js` and no excerpt. An alert or paragraph alone cannot prove that a script is required.
- The reader looks for a matching JSON-LD `articleBody`, then an article, a main section or visible page text. A description alone never qualifies. It sends up to 1,800 characters per excerpt including any title (14,400 for eight pages) plus framing. Input and context limits still apply. Only the application supplies retrieval status to the system message. Model search is separate.
- The first model turn receives a fixed policy, the masked current question and numbered labels containing source type and hostname or `restricted`. It receives no history, quoted body, operator persona or raw target. The adapter accepts just one `read_public_links` call with unique, in-range integers. Duplicate keys, a second declaration, invalid fragments or a missing finish or `[DONE]` stop the read. The answer request exposes no tools. The explicit path skips selection entirely.
- Permission, concurrency, cooldown and attempt limits still apply. Extracts are marked as untrusted data. The reader does not act on text in pages or model responses. This turn is excluded from local conversation history. The destination still sees a request and the model provider can receive readable extracts. Masking recognizes common credentials but cannot detect all secrets. Never submit sensitive URLs, signed share links or confidential content.
