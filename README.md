# BotMenagerie

**A configurable, multi-provider Discord AI bot framework.**

**[完全新手從這裡開始](docs/GETTING-STARTED.zh-TW.md)**　從建立 Discord Bot 到在自己的測試頻道收到第一則 AI 回覆。用家裡的電腦和設定精靈即可開始，不必先學 Git、寫 Python 或租主機。

[English quickstart](docs/QUICKSTART.en.md) · [免費方案、資格與備援](docs/FREE-PROVIDERS.zh-TW.md) · [八個 Discord AI Bot 的使用方式](docs/OSS-COMPARISON.zh-TW.md)

**[下載與校驗](https://github.com/HaruLerrz/BotMenagerie/releases)** · [v0.3.2 版本說明](docs/release-0.3.2/RELEASE.md) · [Windows 安裝包](docs/WINDOWS-UPDATE.md#kit) · [更新與切回](docs/WINDOWS-UPDATE.md#rollback)

在 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 確認 **v0.3.2** 已正式發布後，才使用該版附件及校驗值。若查無此版或仍標示為預發行，請使用當前穩定版及其同版指南。候選複驗請按[離線重建與校驗步驟](docs/release-0.3.2/README.md)，使用同一提交的檔案與摘要。

**從 wheel 或 sdist 閱讀本文時**，可從該版發行頁開啟對應的原始碼，查看 `docs/GETTING-STARTED.zh-TW.md`、`docs/QUICKSTART.en.md` 及 `docs/WINDOWS-UPDATE.md`。

**從 v0.3.1 更新**　請先備份，採用[並存安裝](docs/WINDOWS-UPDATE.md#protect)。這次調整搜尋與取文、影片引文時間碼及來源隔離，保留回答原文，複查權限，並在普通回覆全部送達後才寫入歷史。六個指令維持不變，三個舊版回覆整理選項已停用。[設定與切回注意事項](docs/CONFIGURATION.md)

### 先選回答的可見範圍

**v0.3.2 的 `ask` 只認 `public`。** 私人選 `public=False`，公開選 `public=True`。省略時依 `PUBLIC_DEFAULT`，**出廠公開**。私人只限制 Discord 顯示，供應商仍可能收到問題和角色內容。直接提及及訊息回覆會公開。

首次請限定擁有者及一個私人頻道，將個人與全服務每日上限各設為 3，設 `PUBLIC_DEFAULT=false`、`ABOUT_PUBLIC=false`，關閉進階功能。先用 `public=False`、`web=off`，不要附檔。日常再按[出廠、首次、日常對照](docs/CONFIGURATION.md#daily)逐項選用。可查[提問實例、附件與用量](docs/CONFIGURATION.md#ask-zh)。

換版或切回後，獲准連線時請[逐伺服器核對同步](docs/WINDOWS-UPDATE.md#sync)，重開表單。若欄位不符請取消。`private=True` 僅供辨認 v0.2.0，沒有自動轉換。[v0.2.0 真人紀錄](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978)限當時既有帳戶的一次私人文字回答與重連。v0.3.2 僅作本機離線驗收。

| 你的情況 | 從這裡開始 |
| --- | --- |
| 第一次安裝 | [Windows 安裝與開啟精靈](docs/GETTING-STARTED.zh-TW.md#install)。Windows 包的 `new` 自動初始化。手動安裝 wheel 或 sdist 才在空白設定目錄執行一次 `init --apply`。 |
| 已有設定或需要重裝 | 先停舊程序，照[並存更新與切回](docs/WINDOWS-UPDATE.md)安裝。保留舊環境與用量，不重跑初始化。 |
| 編輯或救回設定 | 從原設定目錄開啟[精靈、角色與備份](docs/SETUP-PROMPT.md)。GUI 預設繁中，可切英文。TUI 與 CLI 共用 [77 欄](docs/OPERATOR-REFERENCE.md)。儲存後執行 `check`。 |
| 核對來源 | [v0.3.2 重建與離線驗證](docs/release-0.3.2/README.md) · [v0.3.1 校驗](docs/release-0.3.1/README.md) · [v0.3.0 封存](docs/release-0.3.0/README.md) · [v0.2.0 歷史校驗](docs/release-0.2.0/README.md) |

[English overview](docs/README.en.md) · [Provider matrix](docs/PROVIDERS.md) · [Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOY.md) · [Roadmap](docs/ROADMAP.md)

> Use the v0.3.2 files and checksums only if [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) lists **v0.3.2** as a full release. If it is missing or marked as a pre-release, use the current stable release and its matching guide. For a standalone wheel or sdist, open the source tree for that release to find `docs/QUICKSTART.en.md` and `docs/WINDOWS-UPDATE.md`.
>
> [English quickstart](docs/QUICKSTART.en.md#2-install-in-an-empty-folder) · [Windows checksums](docs/WINDOWS-UPDATE.md#kit-en) · [Update and rollback](docs/WINDOWS-UPDATE.md#english). Use `public=False` for a private Discord reply. Omission is public at factory settings. Confirm the form after syncing each server. Providers may still receive input.

## 設計目的

讓一個人不需要修改 Python 程式碼，就能替自己的 Discord 伺服器建立 AI 機器人：設定名稱、角色 Prompt、指令群組、可用頻道、使用限制及 AI API 供應商。既有 Bot 的身分、素材、對話、金鑰或部署資料都**不會**成為這個專案的預設值。

**這版已具備：**

- `/menagerie ask`（可改指令群組）、`reset`、`usage`、擁有者限定的 `usage_stats`、`help`、`about`；斜線指令可選私人回覆、經驗證的 JSON 物件、`web=auto/on/off`、兩份附件；直接 @ Bot 也可公開提問並附檔。
- 對話依伺服器、頻道、使用者與公開或私人回覆區分，短期記憶重啟即消失。SQLite 保存含使用者 ID 的每日提問計數，另有 API 用量紀錄，不保存對話本文。請保護資料庫與備份。
- **追問檔案時請重新附上。** 文字、程式碼、試算表、圖片和遠端文件都只用於當輪。帶入引用、網頁取文或影片時也一樣，不會帶入先前對話，這輪的問題、資料、摘要和回答都不寫回記憶。需要時請重新引用訊息或提供連結。下一輪普通對話仍可接續原有記憶。
- 帶素材時不開放本機工具，`web=auto`、`web=off` 都不附加搜尋。需要搜尋時請明選 `web=on`，限管理員和供應商允許的組合，取文須分開。搜尋請求不帶聊天歷史，結果和問答不存入一般記憶。一般聊天只提供搜尋選項而未使用時，記憶照常。詳見[外送與記憶](docs/USAGE-ACCOUNTING.md)。
- 每個伺服器預設開放一般成員（`allow_members: true`、`allowed_role_id: 0`）；可在 `GUILDS_JSON` 中獨立限制角色或僅擁有者。既有明確設定保留。
- 13 個供應商設定選項，透過四種通訊方式實作文字聊天。僅有特定模型的歷史網址測試通過，詳見[能力與實測範圍](docs/PROVIDERS.md)。依實際 model、區域、部署及驗證情況，支援性不同；對話 API 失敗不自動重試。
- Windows、macOS、Linux、Linux VPS、一般雲端 VM、Raspberry Pi 64 位元及 Docker 的建置方式。這些是部署路徑，不代表已在每種設備實機測試。
- **預設不需要聲音／攝影機權限、不抓取任意連結、不開放 Shell 或遠端程式執行。**

**可選能力**

- 所有文字供應商可處理本機擷取的文字、程式碼、CSV 與 XLSX；超出壓縮檔項目數或解壓預算的 XLSX 會被拒絕。工作表、列欄、儲存格或文字超過擷取預算時，可能只讀取部分資料。
- `PROVIDER=onemin` 專用 Unified API 可上傳 PNG/JPG/WEBP/GIF、PDF、Word，支援搜尋、YouTube 網址逐字稿嘗試及 JSON 輸出。供應商提供的來源資料獨立存放。格式整理最多增加一次相容 API 呼叫。實際支援和費用取決於服務商、模型與帳號。
- 預設 `web=auto` 不會依問題用字直接搜尋。1min.AI 互動模式預設關閉。開啟後，僅在本輪提供搜尋工具、模型有效呼叫且權限仍有效時，才會在文字請求後再送一次搜尋。附件及 YouTube 要搭配搜尋，請選 `web=on`。如要確保本輪不搜尋，請選 `web=off`，單在問題寫「不要搜尋」無法保證模型不選用工具。詳見[功能設定](docs/CONFIGURATION.md)與[用量記錄](docs/USAGE-ACCOUNTING.md)。
- 開啟記憶後，同一人在同一伺服器和頻道的普通公開對話（未帶入引用或其他素材），可以用斜線指令、提及或合格的回覆接續。私人對話另存。模型會收到先用已有對話、常識和可用本機工具作答的指引，但仍可能選錯。若選用搜尋，搜尋請求只帶當前問題所需資料，不帶先前對話或中途草稿。當輪未帶歷史時，搜尋可能附上本機工具結果。該輪不寫入記憶。
- [YouTube 影片來源](docs/YOUTUBE.md)逐片顯示逐字稿狀態。可另列同片公開說明欄引文或章節。時間碼定位原文，請核對問答和更正。影片回合不寫入本機記憶，允許引用且可讀時，回覆只引用該頁正文。額外查詢預設關閉。
- [公開 HTTPS 網址讀取](docs/PUBLIC-LINKS.md)預設關閉。開啟 `EXTRA_ENABLED` 和 `URL_READ_ENABLED` 後，各文字供應商均可在 `ask` 勾選 `read_links=true`。無正文時不呼叫模型，有正文時最多一次。標註及回覆的自動選取只開放給內建 1min.AI 端點的 `qwen3.7-flash`，還需啟用互動模式且工具回合數大於零。此路徑可能使用一至兩次模型請求，語意判斷可能出錯。網址讀取請與附件、JSON、強制搜尋與 YouTube 分開使用。即使不取文，影片和一般網頁也要分開提問。
  每次預設最多 8 個網址，可調為 1–8 個。每批最多並行 2 個，排隊與重新導向共用 12 秒。每頁最多讀入 1 MiB，提供最多 1,800 字元的靜態摘錄。回覆會列出文字來源和是否截斷，未截斷也可能只讀到部分內容。
- `EXTRA_ENABLED` 管理搜尋、附件、YouTube 與網址讀取，另有各自開關。`JSON_ENABLED`、`HISTORY_ENABLED` 獨立生效。已知不支援的組合會先拒絕，通過檢查後即使取文失敗或模型逾時仍可能計入一次提問。
- 所有供應商預設採保守能力宣告；原生附件由管理員依模型及端點明確啟用，內建搜尋也需有對應適配器。

**身分、權限與路由**

- `BOT_NAME` 是正式自稱。頻道提醒、指令群組說明、進度及有署名的固定回覆均使用它。角色檔只展開 `{{BOT_NAME}}`，送出時在結尾加上以正式名稱為準的指示，保留其他文字與原檔。模型仍可能答錯，請移除互相衝突的指示。`COMMAND_GROUP`、Discord 帳號名稱與伺服器暱稱各自獨立。
- `GUILDS_JSON` 集中設定所有伺服器、成員／角色權限與 single、allowlist、all、denylist 模式。既有部署可用 `botmenagerie migrate-guilds --apply` 安全遷移。詳見 [頻道政策](docs/CHANNEL-POLICIES.md)。
- 錯誤頻道直接提及時，以本地固定文字指引授權且實際可檢視／傳訊的指定頻道。每個使用者、來源頻道與伺服器各自計算 CD，不使用 AI 或扣本機提問額度。錯誤頻道的 slash 指令提示為私人訊息，獨立於公開提示 CD。
- 指定頻道支援直接提及及同頻道回覆 Bot；未提及時須以文字回覆可核實的本 Bot 訊息，只附檔不會啟動。另需 `MESSAGE_CONTENT_INTENT=true`（同時在 Discord Developer Portal 啟用）和 `REPLY_TO_BOT_ENABLED=true`。
- `REPLY_CONTEXT_ENABLED=true`（預設）：同頻道回覆並提及 Bot，或合格的免提及回覆，僅讀取明確引用的可見文字；上限 2,000 字元且 JSON 資料塊最多 2,400 字元。引用文字可能送往 AI，不下載引用附件。只要帶入原文，整輪就不讀取或更新一般聊天記憶。無法取得原文時，Bot 會在本機提示貼上文字，不呼叫 AI。例外是回覆已核實的本 Bot 訊息，但沒有可引文字時，仍可按本次新問題處理。此時若只送出一般提問，可按設定沿用聊天記憶。
- `THREADS_ENABLED=true`（預設）允許指定頻道下可驗證授權的活躍討論串；實際討論串 ID 各自保存記憶、reset 與提醒 CD。需 Bot 及使用者具備 View Channel、Send Messages in Threads，Bot 另需 Read Message History。私人串需要可驗證的成員資格或管理討論串權限；缺少快取證據時拒絕。程式不主動加入或解封討論串。
- 長回覆依 UTF-16 安全分段；無法保留完整格式時附原始文字檔。普通文字達輸出上限時保留已取得的內容並提示可追問；不完整 JSON 不作成功檔案交付。
- `PROVIDER=onemin` 且 `ONEMIN_INTERACTIVE_ENABLED=true` 時可選擇原生串流文字、基本算術、設定時區的時間工具，以及模型主動要求的一次搜尋升級。僅對相容模型啟用；額外 API 呼叫可能另計費，沒有自動重試。既有 Unified 媒體／搜尋路徑不因工具設定改寫。
- 依用途整理 `.env.example`；冷卻、容量、記憶、附件、分段、預覽、工具輪次等行為上限可設定，仍保留安全及協定上界。僅在同時含有一般檔案 `.env` 與 `.env.example` 的 repository checkout 目錄使用 `botmenagerie organize-env` 只讀預覽，`botmenagerie organize-env --apply` 才進行保留原始賦值的備份與原子重排；缺少的設定僅列註解，避免變更既有行為。

**供應商能力與錯誤處理**　核心執行層依供應商宣告的能力選擇文字、進階媒體／搜尋、互動工具路由，不再判斷特定供應商名稱。設定、訊息、回覆及附件物件的預設除錯表示隱藏敏感內容；拒絕 API Key 佔位值與不安全的 Vertex 區域字串，並停用本框架建立的 Bedrock SDK 生成請求自動重試。這些改動已通過離線回歸測試，不等同實際供應商認證。

**原生附件輸入**　OpenAI-compatible Chat Completions、Anthropic Messages、Gemini／Vertex `generateContent`、Bedrock Converse 新增原生 PNG、JPEG、WebP 與 PDF 請求編碼；只有經管理員按實際模型及端點確認並在 `NATIVE_MEDIA_TYPES` 列出的 MIME 格式才會啟用。既有 1min.AI 的資產上傳／Unified 路徑保持獨立。原生附件直接放進一次生成請求，不另建遠端檔案，不因錯誤自動改用純文字或重送；格式、單檔及總位元組上限在扣除本機額度前檢查。此版本僅完成官方協定核對及模擬測試，仍需個別模型實測。

```dotenv
# 確認模型支援之後，才啟用所需格式（示例，不是任何模型的保證）。
NATIVE_MEDIA_TYPES=image/png,image/jpeg,image/webp,application/pdf
NATIVE_MEDIA_MAX_TOTAL_BYTES=8388608
```

完整設定及驗證方式見 [設定與本機測試](docs/CONFIGURATION.md)。

**可選文字處理**　一般回覆保留重複字句、標點、表情與換行。可選擇 OpenCC 臺灣繁體轉換及指定詞語寫法。文字預覽、最終回覆和新寫入的本機記憶採用相同轉換，既有記憶保持原樣。Discord 表格列表化及程式碼區塊分段只影響顯示。JSON 模式保留原字串。另可選用 1min.AI 啟動模型清單檢查、每輪能力提示及 [Unified 或互動文字模式的 JSON 整理](docs/PROVIDERS.md)（最多額外一次），並保留已回傳的 token 統計。

```dotenv
UI_LOCALE=zh-TW
OUTPUT_LOCALE=zh-TW
DISCORD_TABLE_FORMAT=true
# 可依自訂角色設定名稱變體與保護詞語。
OUTPUT_TERMS_JSON={}
# 一般互動工具與需身分驗證的模型清單查詢，分別決定是否開啟。
ONEMIN_INTERACTIVE_ENABLED=false
ONEMIN_MODEL_CHECK_ENABLED=false
```

各項能力的支援範圍見[供應商表](docs/PROVIDERS.md)。實際 Gateway、第三方帳戶、模型與裝置的可用性仍須依各自的環境驗證。

## 快速開始（Windows）

以下適用於下載原始碼並參與開發的人。第一次使用精靈請走[新手安裝步驟](docs/GETTING-STARTED.zh-TW.md#install)，兩種安裝方式擇一即可。

1. 安裝 Python 3.11 或更新版本，下載此專案並解壓縮；在含 `pyproject.toml` 的資料夾開啟 PowerShell。
2. 建立隔離環境並安裝。最後一行僅供初次設定，已有 `.env` 請略過。

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --only-binary=:all: "pip>=26.3.1"
   .\.venv\Scripts\python.exe -m pip install -e ".[test]"
   .\.venv\Scripts\botmenagerie.exe init --apply
   ```

3. 在這個目錄開啟[設定精靈](docs/GETTING-STARTED.zh-TW.md#wizard)，填妥 `DISCORD_TOKEN`、`GUILDS_JSON`、`OWNER_USER_ID`、`PROVIDER`、`MODEL` 及服務商所需的 `API_KEY` 和 `BASE_URL`，驗證並儲存。`persona.txt` 存放角色 Prompt。也可在本機用純文字編輯器設定。
4. 依[邀請與權限步驟](docs/GETTING-STARTED.zh-TW.md#discord)將 Bot 安裝到測試伺服器。讓 Bot 看得到指定頻道且能發言，確認擁有者可使用應用程式指令。先以 `allow_members=false` 限擁有者使用，依[首次試跑](docs/CONFIGURATION.md#daily)關閉進階功能。逐行檢查及測試，最後一行會連線，須先確認授權和預算。

   ```powershell
   .\.venv\Scripts\botmenagerie.exe check
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\botmenagerie.exe run
   ```

5. 擁有者先核對 `help`、`about`、`usage`，重開表單，確認欄位相符，再以 `/<COMMAND_GROUP> ask` 選 `public=False`。引用、討論串、檔案與搜尋另有權限或供應商條件。

`/menagerie usage` 顯示本機今日提問嘗試次數。模型額度與帳單請到供應商的控制台查看。

## 快速開始（macOS／Linux）

以下同樣適用於原始碼開發。請先[邀請 Bot](docs/GETTING-STARTED.zh-TW.md#discord)。已有 `.env` 就略過 `init --apply`。逐行執行，出錯就停下。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: "pip>=26.3.1"
python -m pip install -e '.[test]'
botmenagerie init --apply
```

依 Windows 第 3 步編輯 `.env` 並儲存，再檢查與啟動。

```bash
botmenagerie check
botmenagerie run
```

若使用 AWS Bedrock 或 Google Vertex AI，分別安裝 `pip install -e '.[bedrock]'` 或 `pip install -e '.[vertex]'`。其身分驗證使用 AWS credentials chain／Google Application Default Credentials，無須把長期金鑰寫入本專案的設定檔。詳見 [PROVIDERS.md](docs/PROVIDERS.md)。

## Docker（Linux VPS／雲端 VM）

1. 依[部署說明](docs/DEPLOY.md)在獨立目錄完成設定與檢查。初次測試把指定伺服器的 `allow_members` 設為 `false`。容器權限和持久化仍待實機驗證。
2. Linux 主機上安裝 Docker Engine 和 Docker Compose，執行：

   ```bash
   docker compose build
   docker compose up -d
   docker compose ps
   docker compose logs --tail=30 bot
   ```

3. 以 `.env` 設定對應的 API 憑證。每日額度重置時區可設 `TIMEZONE=Asia/Taipei` 等 IANA 名稱（預設 UTC）。需要 Bedrock／Vertex 的 Docker 依賴時，設 `INSTALL_EXTRAS=all` 後重新建置。**不要使用 `docker compose down -v`**，以免刪除用量記錄的 volume。
4. 本專案不需要公開任何對外連接埠，Discord Bot 主動建立到 Discord Gateway 的連線。

若使用 Bedrock 或 Vertex，還需要把雲端身分憑證以**最小權限**提供給容器（例如適當的工作負載身分）；本套 Docker 範例不會自動注入這些權限。Raspberry Pi 請使用 64 位元 Linux 與可用的 Python/Docker 基底映像。

## 安全與隱私

一般成員僅可於管理員指定的頻道及已授權討論串使用。在 `GUILDS_JSON` 中將該伺服器設為 `allow_members=false` 即可限擁有者使用。更新程式會保留明確設定。開放班群或公眾前先確認服務商條款、費用上限、隱私告知與 Discord 權限。不要提交個資、API Key、Discord Token、私有 `.env`、對話資料、SQLite 檔案或金鑰備份。對話內容僅保留在受限制的程序記憶體中，**模型供應商與 Discord 可能依各自政策儲存資料**。

[MIT 授權](LICENSE)。後續版本正式發布前，須針對該版程式、相依套件與成品重新檢查授權、機密及公告。

### 受管理身分組標註

開啟 Developer Portal 的 Message Content Intent 並設定 `MESSAGE_CONTENT_INTENT=true` 後，標註 Bot 自己的受管理身分組也能提問。依 Discord 的身分組所有權資料識別，不需要設定名稱或 ID；沿用既有授權、頻道引導與冷卻。同時標註帳號和身分組只觸發一次。


## Persistent API accounting

只有擁有者可用 `/menagerie usage_stats` 查看 API 統計，`days` 可填 1、7 或 30（UTC）。`detailed=true` 可看百分位和功能分類，`export=true` 可匯出每日彙總 CSV。`usage` 依設定時區計算提問次數。未知用量保留空值，實際扣款以供應商帳務為準。詳見[用量紀錄](docs/USAGE-ACCOUNTING.md)。

介面語言預設為 `UI_LOCALE=zh-TW`，也可設為 `en`。切換語言不改變指令選項、模型 ID、JSON 或 CSV 欄位。`OUTPUT_LOCALE` 獨立控制模型輸出的本機文字轉換。Cloudflare `@cf/組織/模型` ID 可正常記錄；舊的遮蔽資料保留原值。
