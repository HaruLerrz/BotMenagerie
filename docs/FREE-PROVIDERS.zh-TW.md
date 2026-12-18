# 取得第一把 AI 金鑰，先用免費額度試一句話

[回到新手教學](GETTING-STARTED.zh-TW.md) · [進階供應商設定](PROVIDERS.md)

**先走 Cloudflare，一家就夠。** 你需要的是一把讓 Mena 向模型送出問題的 API 金鑰。Discord Bot Token 只用來登入 Discord，兩者請分開保管。以下以成年人本人在私人測試伺服器試用純文字為例。

> **停在付款畫面前。** 先確認自己選的是免費方案與免費可用的模型。遇到信用卡、加值、自動儲值、啟用帳單或地區限制就先停下。不要借帳號或繞過限制。既有帳號也要檢查所選帳戶或專案是否早已開通付費。免費 API 不含主機或 24 小時代管。

## Cloudflare Workers AI 主線

1. **註冊。** 從 [Cloudflare 建立帳號說明](https://developers.cloudflare.com/fundamentals/account/create-account/) 選 **Sign up page**，填電子郵件與密碼，按 **Create Account**，到信箱完成驗證。登入後選自己的帳戶。這條 [REST API 路徑](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) 不用購買網域、建立 Worker、建立 AI Gateway 或存入點數。
2. **確認方案。** 在 [Cloudflare 控制台](https://dash.cloudflare.com/) 確認 Workers 方案為 **Free**。開啟 **Workers AI**，確認有免費額度，且能找到下表的 GLM 模型。[產品頁](https://www.cloudflare.com/products/workers-ai/) 標示可以不綁信用卡開始。若只看到付費入口或模型要求付款，改看下方備援。
3. **複製帳戶 ID。** 選 **Workers AI → Use REST API**，在 **Get Account ID** 複製 **Account ID**。找不到時，在正確帳戶按 Ctrl+K（Mac 用 ⌘K），搜尋 `Copy account ID`。[官方圖解](https://developers.cloudflare.com/fundamentals/account/find-account-and-zone-ids/) 也示範從 Workers & Pages 複製。別選成 Zone ID、Discord 使用者 ID 或 Token。
4. **建立專用金鑰。** 回到 **Use REST API → Create a Workers AI API Token**，核對預填權限及範圍，只選這一個帳戶。若改走[自訂權杖](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/)，依 REST 指引只給帳戶層級的 **Workers AI – Read** 和 **Workers AI – Edit**，不要加入其他服務權限。選 **Create API Token → Copy API Token**，立即存進密碼管理器。不要使用 Global API Key。
5. **回到 Mena 設定精靈。** 找到供應商與模型欄位，依下表逐欄填入。API 金鑰欄只貼值，不加 `Bearer` 或引號。

| Mena 欄位 | 你要填的內容 |
|---|---|
| `PROVIDER` | `openai_compatible` |
| `MODEL` | `@cf/zai-org/glm-4.7-flash`，保留開頭的 `@` |
| `BASE_URL` | `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1`，把 `<ACCOUNT_ID>` 連同尖括號換成第 3 步的值 |
| `API_KEY` | 第 4 步的 Cloudflare API Token，確認畫面有遮罩 |

**填完先看網址。** 主機必須恰為 `api.cloudflare.com`，開頭是 `https://`，結尾是 `/ai/v1`。Mena 會依 [Chat Completions 相容端點](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/) 自行加上 `/chat/completions`，請勿重複加，也不用模型頁的 `/ai/run/` 網址。

## Groq 備援

適用於**年滿 18 歲、符合 Groq 開發服務條款且所在地可用**的開發者。[Groq 服務協議](https://console.groq.com/docs/legal/services-agreement) 排除消費用途，並要求遵守出口限制。若不符合資格，請停下或等主線額度重置。

1. **停止正在執行的 Mena。** 到 [Groq Console](https://console.groq.com/login)，用畫面提供的登入方式建立帳號並完成驗證。檢查所選組織為 **Free**。[帳務說明](https://console.groq.com/docs/billing-faqs) 指出升級 Developer 需付款方式。不要升級或綁卡。
2. 在控制台上方選自己能管理的[專案](https://console.groq.com/docs/projects)。到 [Limits](https://console.groq.com/settings/limits) 確認有 `openai/gpt-oss-20b` 的可用額度。若受[模型權限](https://console.groq.com/docs/model-permissions)限制，僅在有權管理的專案允許這一款。
3. 到 [API Keys](https://console.groq.com/keys)，按 **Create API Key**，取名如 `mena-local`，建立後複製金鑰並安全保存。金鑰屬於當下選取的專案。若無建立按鈕，先確認登入帳號有該團隊的 Owner 或 Developer 權限。
4. **先清空舊的 `API_KEY` 與 `BASE_URL`**，再填下表。不要只改供應商，否則舊網址可能將新金鑰送到錯誤服務。

| Mena 欄位 | 切換後的內容 |
|---|---|
| `PROVIDER` | `groq` |
| `MODEL` | `openai/gpt-oss-20b` |
| `BASE_URL` | 保持空白。Mena 預設使用 [Groq 相容端點](https://console.groq.com/docs/openai) `https://api.groq.com/openai/v1` |
| `API_KEY` | 這個專案新建的 Groq 金鑰 |

## 送出第一句之前

- **控管用量。** 第一次只問一個短問題。可先設 `USER_DAILY_LIMIT=3`、`GROUP_DAILY_LIMIT=3`、`MAX_OUTPUT_TOKENS=2048`。前兩項設為 `0` 代表該項沒有本機次數上限。它們無法阻止供應商計費。推理模型可能在輸出上限內先消耗推理用量。
- **縮小外送內容。** 先設 `EXTRA_ENABLED=false`、`HISTORY_ENABLED=false`，不要引用訊息或附檔。問題與系統提示仍會送到所選供應商。先用無個資的測試句，開放其他成員前告知外送對象與用途。
- **完成其餘設定。** 回到[主教學](GETTING-STARTED.zh-TW.md)填完 Discord 與角色欄位，驗證、儲存並重新啟動。設定檢查通過只代表本機設定符合條件。看到真正的模型回答後，再到供應商控制台查用量。
- **收到錯誤。** 401／403 先核對網域、帳戶、權限及金鑰。404 檢查模型 ID 與端點。429 停止重試，按供應商的等待時間或額度重置時間再試。見到費用或付款提示立即停止。
- **若金鑰曾曝光，立即撤銷。** Cloudflare 到 [My Profile → API Tokens](https://dash.cloudflare.com/profile/api-tokens) 的該筆選單選 **Roll → Confirm**，舊值失效。Groq 在原專案的 API Keys 刪除洩漏金鑰後另建一把。更新 Mena 的 `API_KEY`，重新啟動並查帳務。舊備份也可能含密鑰，請勿上傳。

## 免費額度核實表

**官方文件核查日為 2026-12-18。** RPM 是每分鐘請求數，TPM 是每分鐘 token 數，RPD 是每日請求數。每個量的限制各自生效。未列的上限請查自己的控制台，不能視為不限量。

| 供應商與文字模型 | 免費條件與上限 | 到上限時怎麼做 |
|---|---|---|
| Cloudflare [GLM-4.7-Flash](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/)，多語文字對話 | [Workers Free](https://developers.cloudflare.com/workers-ai/platform/pricing/) 每日共 10,000 Neurons，此模型未列於須付費清單。[文字生成預設 300 RPM](https://developers.cloudflare.com/workers-ai/platform/limits/)。未見獨立 TPM／RPD，Neurons 依模型與用量計算，不能換算成固定問答數。 | 免費量用盡會失敗，等 UTC 00:00（臺灣 08:00）重置。Workers Paid 超額可計費。 |
| Groq [GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b)，文字推理 | [Free Plan Limits](https://console.groq.com/docs/rate-limits) 組織共用，10 RPM、8,000 TPM、100 RPD、每日 200,000 tokens。實際值以 Limits 為準。 | 429 時依 `retry-after` 等待。Free 路徑未實測每個新帳號的付款驗證要求。 |
| Gemini `gemini`，文字候選 `gemini-3.1-flash-lite` | [免費層](https://ai.google.dev/gemini-api/docs/pricing) 列輸入、輸出免費。限尚未連結帳單且確有免費層的專案，勿啟用計費。[RPM、輸入 TPM、RPD](https://ai.google.dev/gemini-api/docs/rate-limits) 依模型和專案在 [AI Studio](https://aistudio.google.com/rate-limit) 核對。 | 觸頂會受限，日額度於美國太平洋時間午夜重置。先核對[模型退場表](https://ai.google.dev/gemini-api/docs/deprecations)。 |
| OpenRouter `openrouter`，`openrouter/free` 自動挑選可用免費模型 | [Free](https://openrouter.ai/pricing) 含 API，初始 20 RPM、50 RPD，失敗也計次。未見統一 TPM。毋須為這條路購買點數，若註冊要求付款就停下。 | [限流或餘額不足](https://openrouter.ai/docs/api_reference/limits) 可回 429／402。負餘額也可能擋住免費請求。請等恢復或換路徑。 |

### 帳號、地區與對話資料

- **Cloudflare** 的[隱私政策](https://www.cloudflare.com/privacypolicy/) 說明服務非為未滿 18 歲者設計。[自助條款](https://www.cloudflare.com/terms/) 含制裁及出口限制。未取得涵蓋所有新帳號的地區保證。[Workers AI](https://developers.cloudflare.com/workers-ai/platform/data-usage/) 不用客戶內容訓練模型，仍可能保留營運中繼資料，特定儲存功能及法定例外另計。
- **Groq** 的註冊資格見備援段。沒有逐國開通保證。[資料處理](https://console.groq.com/docs/your-data) 預設不保留一般推理輸入、輸出，仍會保留用量資訊，特定功能、可靠性及濫用調查有例外。未經客戶授權不得拿輸入輸出去訓練。
- **Gemini** 僅作備查。[條款](https://ai.google.dev/gemini-api/terms) 限 18 歲以上專業或商業開發，禁止用於以未滿 18 歲者為對象或可能讓他們使用的服務。一般混齡群請跳過。[支援區域](https://ai.google.dev/gemini-api/docs/available-regions) 含臺灣，在歐洲經濟區、瑞士或英國對使用者提供應用時限付費服務。免費內容可能用於改善產品並由人員審閱。合資格者在 [AI Studio](https://ai.google.dev/gemini-api/docs/api-key) 確認專案與金鑰，再填 `API_KEY`，留空 `BASE_URL`。
- **OpenRouter** 依[條款](https://openrouter.ai/terms) 須滿 18 歲並符合當地法律，另受上游供應商限制。在 [API Keys](https://openrouter.ai/settings/keys) 建立專用金鑰填入 `API_KEY`，留空 `BASE_URL`。[免費路由](https://openrouter.ai/docs/guides/routing/routers/free-router) 每次可能送到不同模型。先查[資料收集設定](https://openrouter.ai/docs/guides/privacy/data-collection)和上游保留政策，若無法確認收件方符合需求，請勿使用。

### 版本與證據界線

- 本篇依 [Public Preview 的設定程式](../src/botmenagerie/config.py)、[供應商接入](../src/botmenagerie/providers.py)和[精靈模板](../src/botmenagerie/setup_template.env) 核對。據 [Issue #13 歷史紀錄](https://github.com/HaruLerrz/BotMenagerie/issues/13)，2026-12-15 曾用上述 Cloudflare 模型完成兩筆 Discord 回覆。本篇未以全新帳號或本版精靈重做端到端驗收，Groq、Gemini、OpenRouter 也只核對文件及程式。
- Cloudflare 文件標示更新日依序為建立帳號 2026-09-17、帳戶 ID 08-03、REST 12-08、建立權杖 12-06、[輪替權杖](https://developers.cloudflare.com/fundamentals/api/how-to/roll-token/) 04-20、相容端點 09-18、定價 12-14、限額 12-11、資料使用 10-16。隱私政策生效於 2025-11-04。自助條款頁另預告 2027-01-15 改版。
- Groq 協議更新於 2026-06-22，Gemini 條款生效於 2026-03-23，OpenRouter 條款更新於 2026-08-31。其餘連結在本次取得的頁面未見明確更新日。每次發行前重新核對免費模型、付款條件、區域、條款及上限，再以乾淨帳號確認流程並記錄日期。
