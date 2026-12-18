# Public links · 公開網址讀取

## 何時會讀取

預設關閉。管理員可在設定精靈的 GUI 或 TUI 編輯 `URL_READ_ENABLED` 和 `URL_READ_MAX_LINKS`，也可以在本機設定檔中修改。上限為 1 至 8，預設 8。舊設定缺少這兩欄時，讀取功能仍會關閉。開啟需要同時設定 `EXTRA_ENABLED=true` 和 `URL_READ_ENABLED=true`。儲存後，讓執行中的 Bot 重新載入設定才會生效。

在設定檔所在目錄，可用以下命令檢查與預覽。最後一行從標準輸入讀取新值，例如輸入 `2`。預覽成功後，加上 `--apply` 再執行即可儲存。

```sh
python -m botmenagerie.setup_wizard list
python -m botmenagerie.setup_wizard check
python -m botmenagerie.setup_wizard set --key URL_READ_MAX_LINKS --stdin-value
```

- 在 Bot 的 `ask` 斜線指令勾選 `read_links`，或在提及／回覆 Bot 的**本次訊息**明確要求「請讀取這個網址」並提供公開 HTTPS 網址。若要讀同頻道引用訊息中的網址，請明確要求「請摘要這些連結」。貼網址、被引用的指令或模型輸出本身不會授權讀取。
- 公開網址讀取和供應商的 `web` 搜尋是分開的功能。讀取時不會自動搜尋。若同時明確指定 `web=on`，仍須符合搜尋設定及供應商能力。請勿同時要求 JSON 輸出。
- 回覆逐項列出已處理的網址狀態。全部無正文時由本機提示，不要求模型猜測。若有正文，文字會交給設定的模型處理，適用其費用與隱私條款。即使全部無法讀取，也可能計入當日提問次數。
- 不要貼上帶密碼、權杖或私人分享參數的網址。若要分析完整投影片或文件，請確認有權分享後匯出 PDF，透過 Discord 附件上傳。須先啟用附件並確認模型支援 PDF。

## What the reader can verify

The administrator must opt in with both `EXTRA_ENABLED=true` and `URL_READ_ENABLED=true`. Each request also needs explicit consent through `ask` → `read_links` or a current mention/reply such as “Please read these links”. The first distinct links up to `URL_READ_MAX_LINKS` (default 8, range 1–8) are considered. Provider search is independent. Save and restart the bot to load changes.

| Status | Meaning and next step |
| --- | --- |
| `html`, `text` | Some static page text was extracted. It can be incomplete. |
| `canva_page_only`, `metadata_only`, `requires_js`, `empty` | No verified document body. A Canva share page cannot establish which slides are available. Export to PDF and use a supported attachment instead. |
| `blocked`, `blocked_redirect`, `access_denied` | A destination was restricted or access was refused. Do not supply credentials. |
| `redirect_loop`, `too_many_redirects` | Try the final public page directly. |
| `rate_limited`, `http_error`, `unavailable` | Rate limit, upstream error or unsuccessful connection. Retry later if appropriate. |
| `unsupported_content`, `unsupported_response`, `invalid_response`, `too_large` | Unsupported type, encoding, response or size. Use an authorized attachment if supported. |

## Boundaries

- Public DNS names and HTTPS port 443 only. The connector checks all returned DNS answers and the connected TLS peer before sending the HTTP request. Each redirect is checked again. IP literals, mixed private/public answers, embedded credentials, recognized login paths and credential parameters are rejected. No environment proxies, stored cookies, JavaScript, linked subresources or automatic crawling.
- Up to four redirects, 256 KiB per response and 1,800 extracted characters per link. Only uncompressed HTML, XHTML or plain text is eligible. At most two simultaneous connections per request, with a 12-second batch timeout and shorter per-hop timeouts. Input and context budgets can further restrict a request.
- Permission, concurrency, cooldown and attempt limits still apply. Extracts are marked as untrusted data. The reader does not act on text in pages or model responses. This turn is excluded from local conversation history. The destination still sees a request and the model provider can receive readable extracts. Avoid sensitive sources.
