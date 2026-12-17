# Explicit public-link reading / 公開網址文字讀取

**Default: disabled.** Set `URL_READ_ENABLED=true` to allow local, bounded, read-only retrieval of publicly accessible HTTPS **HTML or plain text**. `URL_READ_MAX_LINKS` may be 1–8 (default 8). These settings are independent from the provider's `web=auto/on/off` *search* capability. Enabling URL reading permits outbound requests from the machine running the bot. No inbound network ports or model/browser tools are needed.

## User workflow

- Discord slash command: `/<group> ask`, provide literal HTTPS URLs and choose **read_links: true**. This is separate from `web` search.
- Discord mentions or replies: when enabled by the administrator, a user's **current** question must explicitly ask to read/check/open/analyze linked pages. Only then can URLs in that question or the explicitly referenced same-channel message be read. Quoted text by itself cannot turn the feature on; a bot/system message never triggers it.
- The result begins with per-link retrieval statuses. If all links are inaccessible or lack extractable text, the reply is generated locally without an AI provider call. The normal daily question-attempt quota may still apply. When some pages are readable, bounded text is forwarded to the configured model as **untrusted source material**, with disclosure of read status. No fetched page body is saved in conversation history.
- For private/offline or unreliable websites, export the document or slides to PDF and attach the file via the existing Discord attachment feature. The link reader does **not** follow credentials, execute JavaScript, bypass access controls, download PDF/Word/images, or render Canva slides. Canva share-page HTML and metadata never counts as proof of actual slide access.

## Safety contract

- HTTPS only on standard port 443, public DNS names only, no credentials/IP literals. DNS answers are checked by the actual connector **at connection time**; public-only IPs, mixed public/private answers and redirects to blocked targets fail closed. Environment proxies disabled and cookies discarded. Connection TLS verification remains on.
- Maximum 8 URLs, 4 redirects, 256 KiB response per URL, 1,800 extracted characters per URL, short socket/total deadlines and at most 2 simultaneous socket connections. Only HTML/plain text content is accepted; gzip/compressed and binary payloads are refused. Script, style, iframe, SVG and template content is not extracted.
- Fetches occur after authorization, cooldown, concurrency and daily-attempt checks. No credentials, URL queries or response bodies go to application logs, and no URL/body is retained in conversational history. Raw untrusted content may be sent to the chosen AI provider *only if extractable*, with separate provider privacy/billing terms.
- No general web browser, no crawling, no untrusted URL triggering by a model or an automatically quoted instruction. URLs in the configured model's own output are never followed. This component makes no vendor-specific claims about 1min.AI.

## Failure states and troubleshooting

`blocked`/`blocked_redirect`: restricted URL/host/protocol. `access_denied`: site login or permissions. `unsupported_content`: PDF/Office/media file or compressed content; attach as a file. `metadata_only`/`canva_page_only`: some page metadata, but no document/slide text verified. `empty`: no useful static text. `unavailable`/`http_error`: network or upstream status. `too_large`: exceeded request safety budget. Treat these statuses as observed behavior for that specific request, not proof that a site or provider is permanently unavailable.

## VPS instructions / VPS 使用說明

在 VPS 的 `.env` 設定 `URL_READ_ENABLED=true`，重新啟動 Bot 後才會啟用。使用者對自己的訊息或引用訊息**明確要求查閱網址**時才會讀取。每次最多八個，請勿貼登入憑證或私人分享參數。Canva 連結若只提供分享頁、需要 JavaScript 或登入，Q栗會告知讀取範圍；若要分析完整課程投影片，請以 PDF 附件提供。這個能力與 1min.AI 搜尋是不同路徑。

## Verification

Offline: `PYTHONPATH=src python -m pytest -q tests/test_public_links.py` includes URL/DNS/redirect/size/MIME/opt-in/history/quoted-context checks. Real Canva, Windows, Docker and VPS network acceptance requires separate permission and controlled live tests. Do not claim complete cross-platform or Canva slide access based solely on simulated results.
