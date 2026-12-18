# 從零開始，讓 Discord 裡的第一隻 Bot 回你一句話

想像你在自己的 **#mena-test** 頻道選了 `/menagerie ask`，問「請幫一隻綠色的貓取一個名字」。畫面先出現思考提示，接著只有你看見一句回答。**收到與問題有關的文字，才算完成第一次 AI 回覆。** 這是一個練習情境，答案每次都可能不同。

適用 [BotMenagerie 0.2.0.dev12](https://github.com/HaruLerrz/BotMenagerie/tree/68f603a876c70768c243a824d4ffe021c8d7fd73) 公開預覽版，以下簡稱 Mena。文件核對日為 2026-12-18。新帳號、所在地免費資格及這個版本的全程實機操作仍待複驗。[English quickstart](QUICKSTART.en.md)

**先準備**　一部可上網、能保持開機的電腦，以及可收驗證信的電子郵件信箱。本文採成年人自用、僅限自己、一個文字頻道的設定。沒有伺服器也可以從下方建立。無須會寫程式、使用 Git 或租主機。

> [!IMPORTANT]
> 開始前先看[免費方案與資格](FREE-PROVIDERS.zh-TW.md)。這條路徑以 Workers Free 為例。遇到綁卡、付款、升級、資格不符或無法確認費用的畫面就停。已經是付費帳號的人也要先確認用量與計費方式。

[建立 Bot](#discord) · [取得 AI 金鑰](#provider) · [安裝](#install) · [設定精靈](#wizard) · [第一次回覆](#reply) · [排錯](#trouble)

## 先看懂一則問題怎麼走

```text
你在 Discord 測試頻道使用 /menagerie ask
  ↓ Discord 將指令送給已登入的 Bot
電腦上的 Mena 檢查誰在問、在哪裡問、還剩幾次
  ↓ 帶著角色指示與問題，向選定的 AI 服務請求回答
模型產生文字 → Mena 把答案送回 Discord
```

| 你會遇到的名字 | 它負責什麼 | 要保管的東西 |
| --- | --- | --- |
| Discord 個人帳號 | 你本人，負責建立與管理 | 個人密碼只在官方登入畫面使用 |
| Server / Guild、Channel | 一個伺服器可以有多個文字或語音頻道 | 自己、伺服器、頻道各有一個數字 ID |
| Application、Bot | 前者存放應用設定，後者是伺服器中出現的機器人帳號 | Bot Token 讓程式以 Bot 身分登入 |
| Provider、Model | 服務商提供 API，模型負責寫出回答 | API Key 授權使用該服務的額度 |
| Mena、精靈、Prompt | Mena 在電腦上運作，精靈幫你填設定，Prompt 是給模型的角色指示 | `.env` 保存設定和金鑰，`persona.txt` 存放角色指示 |

<details>
<summary>還在選工具？先看五種使用方式</summary>

| 專案 | 想先做的事 |
| --- | --- |
| BotMenagerie | 在本機精靈設定服務商、頻道與每日提問上限 |
| llmcord | 從一則 Discord 回覆分出另一段對話 |
| Dango | 從網頁設定，讓 AI 查閱指定文件或使用工具 |
| TomoriBot | 在 Discord 經營多個角色及持久記憶 |
| PigPig | 把 AI、點歌、遊戲、提醒放在同一個 Bot |

[八個專案的版本、來源、授權與資料留存](OSS-COMPARISON.zh-TW.md)列出各項依據。繼續本教學不需下載其他專案。

</details>

<a name="discord"></a>

## 在 Discord 建立機器人，邀進測試伺服器

做完這一節，你會有一個暫時離線的 Bot、一組只有你知道的 Bot Token，以及三個稍後填入精靈的數字 ID。請用電腦版或網頁版操作，先用只有自己的測試伺服器。

### 建立測試空間

1. 已有 Discord 帳號可直接登入。新使用者先確認符合[所在地的年齡要求](https://support.discord.com/hc/zh-tw/articles/360040724612)，再到 [Discord 註冊](https://discord.com/register)。依畫面填寫資料，到信箱按 **Verify Email**，若系統要求其他驗證，請依官方提示完成。[帳號圖解](https://support.discord.com/hc/en-us/articles/360033931551-Getting-Started)
2. 在 Discord 左側伺服器列表按 **＋** → **Create My Own**（自行建立），選朋友用的伺服器或略過分類，取名「Mena 練習室」，按 **Create**。先不用邀請其他人。[建立伺服器圖解](https://support.discord.com/hc/en-us/articles/204849977-How-do-I-create-a-server)
3. 在「文字頻道」旁按 **＋**，選 **Text**（文字），名稱填 `mena-test`，按 **Create Channel**。看到 **#mena-test** 就完成了。也可以直接用預設的一般文字頻道，後續都用同一個。第一次先避開討論串、論壇及語音頻道。

### 複製三個 ID

打開 Discord 左下角齒輪 **使用者設定 → 進階 → 開發者模式**，開啟後關閉設定。回到測試伺服器，依序用滑鼠右鍵複製，分開保存在本機。[官方 ID 圖解](https://support.discord.com/hc/en-us/articles/206346498-Where-can-I-find-my-User-Server-Message-ID)

| 在哪裡按右鍵 | 選哪一項 | 之後填在哪裡 |
| --- | --- | --- |
| 成員列表裡你自己的名字 | Copy User ID（複製使用者 ID） | `OWNER_USER_ID`，授權你本人管理 Mena |
| 左側「Mena 練習室」伺服器圖示 | Copy Server ID（複製伺服器 ID） | Guild 設定的伺服器 ID |
| **#mena-test** 頻道名稱 | Copy Channel ID（複製頻道 ID） | `single` 模式唯一的頻道 ID |

保留完整數字，別加 `#`、`@` 或空格。不要用試算表轉存長數字，尾數可能被改掉。Owner 請填自己的 ID，填成 Bot 或 Application 的 ID 會讓「限本人」驗收失敗。

### 建立 Application，保管 Bot Token

1. 用同一帳號登入 [Discord Developer Portal](https://discord.com/developers/applications)，在 Applications 頁選新增應用程式（**New Application**），取名如 `MenaPractice`，閱讀並同意適用條款後按 **Create**。
2. 新建的 Application 預設已有機器人帳號。左側點 **Bot**，找到 **Token → Reset Token**。確認後若要求雙重驗證，請只在 Discord 官方頁面操作。[重設 Token 圖解](https://support-dev.discord.com/hc/en-us/articles/6470840524311-Why-can-t-I-copy-my-bot-s-token)
3. 立即複製到自己的密碼管理器，稍後填入精靈的 `DISCORD_TOKEN`。離開後通常無法再看原值。**不要傳給任何人、貼進聊天、指令列、GitHub 或截圖。** 若已外洩，立即重設，更新精靈中的值、儲存並重新啟動 Bot。
4. 保持 **Privileged Gateway Intents** 下的三個特權開關關閉。第一次用斜線指令，Mena 的 `MESSAGE_CONTENT_INTENT` 也保持 `false`。

Mena 透過 [Discord Gateway 接收互動](https://docs.discord.com/developers/interactions/receiving-and-responding)。新應用的 **Interactions Endpoint URL** 保持空白，不必架設網站、開放連接埠或安裝官方範例中的 JavaScript 工具。Application ID、Public Key、Client Secret 都不能當作 Bot Token。

### 安裝到伺服器

在同一個 Application 左側點 **Installation**，按下表由上往下操作。可對照[官方安裝設定圖](https://docs.discord.com/developers/quick-start/getting-started#adding-scopes-and-bot-permissions)。

| 畫面區域 | 操作 |
| --- | --- |
| Installation Contexts | 啟用 **Guild Install**（伺服器安裝）。此教學不需要 User Install。 |
| Install Link | 選 **Discord Provided Link**，下方會出現預設安裝設定。 |
| Default Install Settings → Guild Install → Scopes | 選 `bot` 和 `applications.commands`，讓機器人加入伺服器並提供斜線指令。 |
| Permissions | 在空白測試伺服器先只選 **View Channels**（檢視頻道）與 **Send Messages**（傳送訊息）。不授予 Administrator、管理伺服器或管理身分組。 |
| Save Changes | 有儲存提示就按下。回到 **Install Link**，複製安裝網址，在瀏覽器開啟。 |

選 **Add to server**，確認伺服器為「Mena 練習室」，依提示繼續、核對要求的權限，再按 **Authorize**。只選「加入我的應用程式」無法完成這一步。如果找不到目標伺服器，請先確認登入的個人帳號是伺服器擁有者或具備「管理伺服器」權限。[邀請與授權圖解](https://support.discord.com/hc/en-us/articles/21334461140375-Using-Apps-on-Discord)

**檢查點**　到「伺服器設定 → 整合 → 機器人與應用程式」或成員列表確認 Bot 已加入。**此時顯示離線是正常的。** 稍後電腦上的 Mena 啟動，才會登入 Discord，並為設定中的伺服器同步斜線指令。請在指定頻道使用，Mena 不處理私訊。指令的 `private` 選項只控制回覆在 Discord 對誰可見，問題仍會送到你選的 AI 服務。

### 權限不夠時，先找出是哪個功能

**只做首次文字提問，可以直接往下讀。** 如果無法使用，右鍵 **#mena-test → 編輯頻道 → 權限**。確認 Bot 看得到頻道且可以發言，你的帳號能在該頻道使用應用程式指令（**Use Application Commands**）。頻道設定可能覆寫伺服器的身分組權限。[頻道權限圖解](https://support.discord.com/hc/en-us/articles/214836687-Discord-Roles-and-Permissions)

Mena 的 `single` 只指定一個頻道，但啟用討論串時，符合條件的子討論串也能沿用該頻道。只想在一個文字頻道先由自己測試，請在精靈關閉允許一般成員使用（`allow_members=false`）和討論串（`THREADS_ENABLED=false`）。這不會自動更改 Discord 對其他頻道的可見性。

| 之後想用的功能 | 需要再確認的項目 |
| --- | --- |
| 引用同頻道舊訊息 | 你與 Bot 都要能看頻道、讀取訊息歷史（Read Message History）。只會納入可讀取的內容。 |
| 在討論串問答 | 開啟 `THREADS_ENABLED`，雙方都要看得到並可在討論串發言（Send Messages in Threads），Bot 還需要讀取訊息歷史。私人討論串請先加入雙方。 |
| Bot 傳送檔案，如 JSON 或 CSV | 在需要的頻道授予 Bot **Attach Files**。 |
| 直接回覆 Bot 且不標註它 | 先確認可讀取原訊息，再到 Portal → Bot 開啟 **Message Content Intent**，按提示儲存或申請核准。精靈設定 `MESSAGE_CONTENT_INTENT=true` 和 `REPLY_TO_BOT_ENABLED=true`，儲存後重新啟動。一般斜線指令不必開啟。 |

<details>
<summary>Discord 來源與查核日期</summary>

2026-12-18 查閱上述 Discord 官方文件及 [Gateway 意圖](https://docs.discord.com/developers/events/gateway#message-content-intent)、[權限定義](https://docs.discord.com/developers/topics/permissions)。說明中心列出的更新日期為年齡 2026-09-22、帳號及頻道權限 2025-07-18、伺服器 2024-05-29、ID 2025-04-15、Token 2025-05-27、邀請授權 2024-09-24。開發者文件未標示各頁更新日。圖解連至 Discord 官方頁面，本次未以新帳號登入實測，按鈕文字可能依語系或改版略有不同。

Mena 行為依據為 [Discord 連線、指令與訊息處理](../src/botmenagerie/discord_bot.py)、[頻道政策](../src/botmenagerie/channel_policy.py)、[討論串與引用權限](../src/botmenagerie/routing.py)及[設定範本](../src/botmenagerie/setup_template.env)。

</details>

<a name="provider"></a>

## 取得 AI 金鑰，先設好停損點

**主線用 Cloudflare Workers AI。** 這裡只需要帳號、Account ID 和一把專用 API Token。Mena 會直接連線相容 API，無須註冊網域、建立 Worker 或 AI Gateway。

1. 開啟 [Cloudflare 儀表板](https://dash.cloudflare.com/)，用本人信箱註冊、驗證信箱，登入後選自己的帳號。檢查 **Workers Free** 方案和當日用量。若帳號下有多人共用的專案，先找出本次使用的帳號及計費範圍。
2. 在帳號內找 **Workers AI → Use REST API**。按 **Get Account ID** 取得 Account ID，待會填在網址中。它和 Discord 的三個 ID 用途不同。
3. 按 **Create a Workers AI API Token**，核對只允許本次帳號的 Workers AI **Read** 和 **Edit**，再按 **Create API Token → Copy API Token**。將它存在密碼管理器，取名如「Mena 的 Cloudflare 金鑰」。不選 Global API Key。[官方逐步說明](https://developers.cloudflare.com/workers-ai/get-started/rest-api/)
4. 確認控制台仍有 [GLM-4.7-Flash](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/) 且在可用額度內。先不執行官方範例的 API 請求。把第一次額度留給 Discord 裡的練習。

**檢查點**　手上應有兩把不同的秘密（Discord Bot Token、Cloudflare API Token），以及 Cloudflare Account ID。若拿不到免費資格，先查[備援 Groq 的適用條件與金鑰流程](FREE-PROVIDERS.zh-TW.md#groq-備援)。Groq 路線使用 Discord Bot Token 和 Groq 金鑰，不用 Cloudflare 帳號。兩條路都不符合時，可以先安裝程式，完成 `init --apply` 後停下，等取得金鑰再設定。

<a name="install"></a>

## 在電腦上安裝 Mena

以下只選一種作業系統。每個指令區塊都可以複製，**逐行執行，上一行成功才往下**。不要複製畫面上的 `PS C:\…>` 或 `$` 提示字。遇到紅字或錯誤就先看[排錯](#trouble)。請自行輸入或只複製本文指令，安裝時不需要貼上任何金鑰。

### Windows 主線

1. 到 [Python 官方 Windows 下載頁](https://www.python.org/downloads/windows/) 取得 **Python Install Manager**。安裝後，從開始功能表搜尋 **PowerShell**，用一般使用者身分開啟。已安裝 Python 3.12 可直接檢查版本。若使用新的安裝管理器而還沒有 3.12，先執行 `py install 3.12`。[安裝管理器說明](https://docs.python.org/3/using/windows.html)
2. 輸入以下兩行。第一行應顯示 `Python 3.12.x`。第二行應出現小視窗，確認後關掉。這是 Tk，設定精靈會用它顯示操作畫面。

```powershell
py -3.12 --version
py -3.12 -m tkinter
```

3. 在個人資料夾中選一個不會同步到雲端或其他電腦的位置，以下以 `$HOME` 為例。建立名為 `MenaFirst` 的空資料夾。若同名資料夾已存在，先停下確認，請勿覆蓋或刪除。`.venv` 是這套程式專用的 Python 環境，直接呼叫它即可，不必修改 PowerShell 執行原則。

```powershell
cd $HOME
mkdir MenaFirst
cd MenaFirst
py -3.12 -m venv .venv
```

4. 從固定版本的 GitHub 原始碼安裝，請保留完整網址。此步會連網下載程式及相依套件。完成後檢查套件名稱和版本，再建立第一次設定用的兩個檔案。

```powershell
.\.venv\Scripts\python.exe -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/68f603a876c70768c243a824d4ffe021c8d7fd73.zip"
.\.venv\Scripts\python.exe -m pip show botmenagerie
.\.venv\Scripts\botmenagerie.exe init --apply
Get-ChildItem -Force -Name
```

**檢查點**　版本應為 `0.2.0.dev12`，目錄內應有 `.venv`、`.env` 與 `persona.txt`。`init --apply` 只做一次。這種安裝沒有 `.env.example`，不用執行 `organize-env`。即使已看到設定檔，Bot 仍會離線。

5. 在同一個 PowerShell 視窗啟動精靈。視窗開著時終端機會等待，這是正常現象。

```powershell
.\.venv\Scripts\python.exe -m botmenagerie.setup_wizard gui
```

<details>
<summary>macOS 或 Linux 有桌面環境</summary>

確認 `python3 --version` 為 3.11 以上。macOS 可用 [Python 官方安裝程式](https://www.python.org/downloads/macos/)。Ubuntu 若缺元件，在自己管理的電腦上透過系統套件管理器安裝 `python3-venv`、`python3-tk`。`python3 -m tkinter` 應能顯示小視窗。關閉它後執行下列指令。資料夾已存在就先停，不要重做初始化。

```sh
mkdir -m 700 "$HOME/MenaFirst"
cd "$HOME/MenaFirst"
python3 -m venv .venv
.venv/bin/python -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/68f603a876c70768c243a824d4ffe021c8d7fd73.zip"
.venv/bin/python -m pip show botmenagerie
.venv/bin/botmenagerie init --apply
.venv/bin/python -m botmenagerie.setup_wizard gui
```

後續把 `.\.venv\Scripts\botmenagerie.exe` 換成 `.venv/bin/botmenagerie`。不需要 sudo 啟動 Bot。

</details>

<details>
<summary>沒有桌面或透過 SSH，改用英文 TUI 選單與 CLI</summary>

沿用 Linux 步驟，略過 Tk 視窗和最後一行 GUI。使用自己信任的互動終端，在同一個設定目錄執行這行指令。

```sh
.venv/bin/python -m botmenagerie.setup_wizard tui
```

看下一節的欄位表，輸入欄位前的號碼來編輯。金鑰欄輸入時不會回顯，其他欄位可能顯示帳號網址或 ID，請勿分享畫面。`g → a` 新增伺服器，依序填伺服器 ID、`single`、頻道 ID、`N`、`0`，提醒頻道按 Enter 留空，完成後自動回主選單。這時 `b` 會開啟 `.env` 回復選單。`r` 設定服務商、模型和 URL，另用 `API_KEY` 的號碼填金鑰。**`r` 裡直接按 Enter 代表維持舊值**，要清除 URL 請用 `BASE_URL` 的欄位號碼改成空白。`v` 驗證，`s` 後輸入 `y` 儲存，`q` 離開。

要編輯角色可用 `p → e`，輸入完整替換文字，另起一行輸入 `.save` 再確認。離開 TUI 後可以用下列 CLI 查本機狀態。`list` 顯示哪些欄位已有值，不代表值有效。請勿將輸出整份貼到公眾頻道。

```sh
.venv/bin/python -m botmenagerie.setup_wizard list
.venv/bin/python -m botmenagerie.setup_wizard check
.venv/bin/botmenagerie check
```

完成下節設定，確認金鑰、額度及權限後，才用 `.venv/bin/botmenagerie run` 連線。關閉終端或中斷 SSH 可能讓程式停止。

</details>

<a name="wizard"></a>

## 用設定精靈填好第一個角色

剛開始先用內建角色。這次只想讓你本人在 **#mena-test** 成功問一句，其他欄位暫時維持原值。視窗較小時，用上方「設定類別」換頁，在頁面右側捲動。`true` 表示開，`false` 表示關。

### 登入與識別

![Windows 精靈的登入與識別頁，右側有編輯伺服器，底部有儲存及驗證](acceptance/windows-2026-12-17/screenshots/01-mena-first-run-zh.jpg)

*圖一是既有 Windows 隔離環境的定位圖，拍攝時還沒初始化。看最上方語言，以及 `GUILDS_JSON` 右邊的「編輯伺服器」。正常完成初始化後不應出現圖底的 Prompt 缺檔提示。*

| 欄位 | 第一次怎麼填 |
| --- | --- |
| `DISCORD_TOKEN` | 點進欄位按 Ctrl+A，全選後貼上 Discord Bot Token。預設佔位也顯示星號，不能憑星號判斷已經填好。 |
| `OWNER_USER_ID` | 把 `0` 換成你自己的數字 ID。 |
| `BOT_NAME` | 先保留 `Menagerie`，這會影響角色自稱。Discord 的帳號名稱或伺服器暱稱需在 Discord 另改。 |
| `COMMAND_GROUP` | 保留 `menagerie`，不要加斜線。若改為 `garden`，後續就要選 `/garden ask`。 |
| `PROMPT_FILE` | 保留 `persona.txt`。先不要改檔名。 |
| `GUILDS_JSON` | 點右側「編輯伺服器」。不必手動輸入 JSON。 |

### 讓 Bot 只接受你在一個頻道的提問

![伺服器編輯視窗，從上到下有伺服器 ID、政策、頻道 ID、成員、身分組和提醒頻道](acceptance/windows-2026-12-17/screenshots/22-mena-guild-zh.jpg)

*圖二使用虛構資料示範有身分組的情況。不要複製圖中的數字或 `true`。這次改用下表的本人限定設定。*

1. **伺服器 ID** 貼上「Mena 練習室」的 ID，**頻道政策** 選 `single`。
2. **頻道 ID** 只貼上 **#mena-test** 的 ID。**允許成員** 選 `false`，**允許的身分組 ID** 填 `0`，**提醒用頻道 ID** 留空。
3. 按 **暫存新增／更新**。上方清單應只有你要的伺服器，政策為 `single`、頻道數為 `1`、允許成員為「否」。如果填錯，點選舊列再更新。若誤加另一個伺服器，選取後用「暫存移除」並核對。
4. 按 **完成，稍後儲存**。回主視窗後 `GUILDS_JSON` 應不再是 `[]`。先不要關閉，接下來填完模型再一起儲存。

### 模型與服務

先選服務商，再填模型、網址與金鑰。下面兩欄**只選一欄照做**。每次切換都要先停掉正在跑的 Bot，清空舊的 `API_KEY` 和 `BASE_URL`，再重新填好四項，避免把新金鑰送到上一家的主機。

| 欄位 | Cloudflare 主線 | [Groq 備援](FREE-PROVIDERS.zh-TW.md#groq-備援) |
| --- | --- | --- |
| `PROVIDER` | `openai_compatible` | `groq` |
| `MODEL` | `@cf/zai-org/glm-4.7-flash` | `openai/gpt-oss-20b` |
| `BASE_URL` | 複製下方格式，換入自己的 Account ID | 整格清空，使用內建網址 |
| `API_KEY` | Cloudflare 的 Workers AI API Token | 這個 Groq 專案的金鑰 |

```text
https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1
```

Cloudflare 請把 `<ACCOUNT_ID>` 整段連同尖括號替換，主機一定是 `api.cloudflare.com`。結尾留在 `/ai/v1`。Mena 會自行加上 `/chat/completions`。金鑰只填值，不加 `Bearer`、引號或空白。不要把金鑰放進網址。`ALLOW_INSECURE_HTTP` 留在 `false`。

### 額度、時區與隱私

以下為**建議覆寫**，部分預設值較寬鬆。第一次只問短文字，不給附件、不引用其他訊息。

| 設定類別 | 要改的欄位 | 原因 |
| --- | --- | --- |
| Discord 互動 | `PUBLIC_DEFAULT=false`，`MESSAGE_CONTENT_INTENT=false` | 斜線提問預設限本人看見，無須開完整訊息內容權限。直接提及 Bot 仍可能公開回覆，練習請只用斜線。 |
| Discord 互動 | `THREADS_ENABLED=false`、`REPLY_CONTEXT_ENABLED=false`、`WRONG_CHANNEL_HINT_ENABLED=false` | 先限原頻道，不帶引用內容，不在其他頻道提示。 |
| 模型與服務 | `MAX_OUTPUT_TOKENS=2048` | 限制每次輸出，太低可能在產生可見文字前就用完。 |
| 額度與記憶 | `USER_DAILY_LIMIT=3`、`GROUP_DAILY_LIMIT=3` | 每人和整個服務各限每天 3 次嘗試。`0` 代表該項不限次，失敗也可能已計入。 |
| 額度與記憶 | `TIMEZONE=Asia/Taipei` | 本機每日次數依臺灣時區計算。`usage_stats` 以世界標準時間（UTC）的日期統計，供應商有自己的重置時間。 |
| 進階能力 | `EXTRA_ENABLED=false`、`HISTORY_ENABLED=false` | 先關閉額外能力與本機對話記憶。當次問題與角色指示仍會送給供應商。 |

這些次數限制無法設定供應商的付款上限。請在供應商控制台確認方案，**不要為排除錯誤而開通計費**。

### 先儲存設定，再決定要不要改角色

1. 按主視窗底部 **驗證**。看到「設定驗證通過。」再按 **儲存**，核對要變更的欄位名稱，按 **確定**。
2. 看見「已儲存；未啟動服務。」代表 `.env` 已寫入。右上角的語言選單也要經過這次儲存才會記住。若關閉時詢問捨棄變更，按「取消」會留在原視窗，可回去儲存。
3. **初次建議直接關閉精靈，跳到[讓 Bot 上線](#reply)。** 如果想先試角色，請在「角色 Prompt」的文字框加入「請用繁體中文，每次用一句話回答。」按 **預覽** 看實際內容，再按 **儲存並備份 → 確定**。主視窗「儲存」只負責設定，Prompt 必須另外儲存。回到 Discord 前啟動 Mena。

![英文模式的 Prompt 預覽，顯示角色文字及最後加入的正式名稱](acceptance/windows-2026-12-17/screenshots/25-mena-prompt-preview-en.jpg)

*圖三是英文介面的虛構角色。預覽會展開 `{{BOT_NAME}}` 並附上正式名稱。只按「產生草稿」「預覽」或「匯出草稿」不會替換使用中的角色。切勿把密碼、私人對話或金鑰放進角色文字。*

<a name="reply"></a>

## 讓 Bot 上線，確認第一則回答

### 先做本機檢查

關閉已儲存的精靈，回到原本的 PowerShell。若另開視窗，先執行 `cd "$HOME\MenaFirst"`。

```powershell
.\.venv\Scripts\botmenagerie.exe check
```

看到 `Configuration OK` 才繼續。這一步只驗證本機設定格式、檔案和文字處理。相容端點也支援無金鑰的本地服務，所以即使通過，仍要確認 Cloudflare 的 `API_KEY` 真的填好。

### 再連線

以下是 Windows 指令。若使用 macOS 或 Linux，請改用 `.venv/bin/botmenagerie run`。

```powershell
.\.venv\Scripts\botmenagerie.exe run
```

保持視窗開著。看到 `Bot connected` 後回 Discord。不要同時開兩個 `run`。

| 順序 | 在 **#mena-test** 的輸入框怎麼做 | 成功時看到什麼 |
| --- | --- | --- |
| 1 | 打 `/`，在選單選自己的 Bot 和 `/menagerie help` | 顯示使用說明，這步不請 AI 生成。 |
| 2 | 選 `/menagerie usage` | 顯示本機今日提問計數，記下目前數字。 |
| 3 | 確認供應商仍有免費額度，選 `/menagerie ask` | 看到必填的 `question` 及其他選項。 |
| 4 | `question` 填「請幫一隻綠色的貓取一個名字，只回兩個字。」`private` 選 `True`，`web` 選「不搜尋」（`off`），不附檔，按 Enter 一次 | 思考提示後出現回答。只看到提示、錯誤或用量增加，都還不算收到答案。 |
| 5 | 再查 `/menagerie usage`，擁有者可查 `/menagerie usage_stats`，另開服務商用量頁 | 分別比對本機嘗試次數、API 統計與實際額度。未提供的 token 數不能當成零。 |

若曾改過 `COMMAND_GROUP`，請在選單使用新名稱。`private` 只控制 Discord 回覆可見性，Discord 與供應商仍會依各自政策處理內容。

### 停止、重開與練習

- 按 **Ctrl+C** 停止，等到 PowerShell 提示字回來再關視窗。Bot 會下線。
- 下次開 PowerShell，執行 `cd "$HOME\MenaFirst"`，重做 `check` 和 `run`。只用 `/menagerie help` 就能確認重新連線，無須再花一次模型額度。
- **可選練習**　停機後重開精靈，改角色並「儲存並備份」，重新啟動。確認尚有額度才再問一句。若想撤銷，先停機，進「角色 Prompt → 回復 Prompt」，選正確的目標與版本、檢視差異、繼續回復並確認。切換選取後須重新看差異。回復完成後再重啟。[備份與救援](SETUP-PROMPT.md)
- 個人電腦睡眠、斷網或程式停止時，Bot 不能持續服務。需要 24 小時運作再讀 [VPS 與 Docker 部署](DEPLOY.md)。主機、儲存、電費和網路成本另計。

<a name="trouble"></a>

## 卡住時，從最後成功的一步往下找

**先停下連續重試。** 只有在確定是哪一關失敗後才改那一項。需要重新編輯時，先用 Ctrl+C 停止 Mena，在原設定資料夾重新開啟精靈，儲存後再做 `check`、`run`。不要重做 `init --apply`。

### 第一關　打不開精靈或本機驗證沒通過

| 看到什麼 | 先做哪一件事 |
| --- | --- |
| PowerShell 找不到 `py` 或版本不符 | 重開 PowerShell，檢查 `py -3.12 --version`。舊版啟動器若不認得 `py install`，從[官方入口](https://www.python.org/downloads/windows/)確認安裝管理器及執行環境。 |
| 找不到 `.venv`、`botmenagerie` 或啟動指令被擋 | 回到 `cd "$HOME\MenaFirst"`，用 `Get-ChildItem -Force -Name` 找 `.venv`。直接使用上方 `.exe` 完整相對路徑，免執行 `Activate.ps1`。若缺套件，重新做 pip 安裝那一行。 |
| 找不到 Tk 或沒顯示畫面 | 用 `py -3.12 -m tkinter` 檢查 Tk。確認安裝包含 Tcl/Tk。Linux 無桌面環境請用 TUI。 |
| 找不到 Prompt，或 `Existing .env` | 確認在原設定目錄，`PROMPT_FILE` 指向存在的普通 UTF-8 文字檔，內容非空、最多 64 KiB。若已有 `.env`，先保護備份並找回原角色檔，不刪設定硬闖初始化。 |
| `MODEL`、`OWNER_USER_ID` 或 `GUILDS_JSON` 錯誤 | 取代所有佔位文字與 `0` 的 Owner 值。開「編輯伺服器」，核對兩個 ID 沒填反、`single` 只有一個頻道，先暫存再回主視窗儲存。 |
| 精靈儲存正確，`check` 或上線後仍使用舊值 | 先確認只開了一個 Bot、使用同一個工作目錄。啟動時同名環境變數優先於 `.env`。用乾淨的終端查明變數來源，不要把變數值列印出來。 |

### 第二關　`check` 成功，Discord 卻沒反應

1. **Bot 離線** → 確認 `run` 的視窗還在、電腦沒睡眠，查看是否有 `Bot connected`。若登入失敗，重新核對 Discord 的 Bot Token。若提示不允許的 Intent，先把 `MESSAGE_CONTENT_INTENT` 改回 `false`。不必為第一句開管理員權限。
2. **已上線但找不到指令** → 在測試伺服器的文字頻道輸入 `/`，核對 `COMMAND_GROUP`。確認用的是安裝到伺服器的邀請連結、同一個 Application，以及正確的伺服器 ID。檢查「整合」中的指令存取、成員的使用應用程式指令權限，再重新開啟 Discord。同步失敗時先修正權限再重啟。
3. **指令出現，提示頻道或權限不符** → 查 Bot 和你在該頻道的檢視、傳送權限。確認發問者的帳號就是 `OWNER_USER_ID`，測試頻道的 ID 與暫存後儲存的那一個相同。先回原文字頻道，不用私訊或討論串。
4. **`help` 正常，`ask` 才失敗** → 先查 `usage`、`usage_stats` 與服務商控制台，進入第三關。不要重設已能登入的 Discord Token。

### 第三關　服務商拒絕請求或答案異常

若介面僅顯示安全摘要，請搭配供應商控制台的狀態判讀。不同供應商的錯誤碼可能有不同原因。

| 線索 | 處理方式 |
| --- | --- |
| 401 或 403 | 確認錯誤來自模型服務。先看網址主機，再核對帳號、Token 權限、地區與模型使用資格。必要時撤銷並重建該服務的金鑰。 |
| 404 或找不到模型 | 到官方模型頁逐字核對 `MODEL`。Cloudflare 的網址應以 `/ai/v1` 結尾，Groq 的 `BASE_URL` 應清空。模型退場時依[核實表](FREE-PROVIDERS.zh-TW.md)換整組設定。 |
| 429、額度耗盡、回覆太頻繁 | 先辨認是本機每日上限、短暫冷卻，或服務商每分鐘與每日額度。依等待時間或重置時間再試一次，不要迴圈重送或自動升級。 |
| 只有思考提示、回覆空白或截斷 | 檢查連線、用量及 `MAX_OUTPUT_TOKENS`。先移除附件、搜尋和 JSON，試很短的純文字。模型推理可能先用掉輸出額度。仍失敗就保留脫敏錯誤，不盲目加大用量。 |
| 角色沒改變 | 檢查 `BOT_NAME`、`PROMPT_FILE`，在「角色 Prompt」按預覽並確認有執行「儲存並備份」。重啟後用 `/menagerie reset` 清除自己在當前頻道的本機脈絡。介面語言不保證模型回答語言。 |
| 本機可用，Docker 換版後失效 | 限另行使用原始碼部署的人。在含 `compose.yaml` 的目錄用 `docker compose ps` 確認狀態。檢查映像、`.env`、角色檔掛載與資料卷。單純 restart 不會重新載入 Compose 更新的環境變數。依[部署文件](DEPLOY.md)處理，別刪除資料卷或同時啟動兩個 Bot。 |

## 第一次成功與安全檢查

- [ ] 我的 Bot 加入正確的測試伺服器，沒有 Administrator 權限。只有我能在指定頻道要求模型生成。
- [ ] 我確認了免費方案、當期資格與剩餘額度，沒有開通付款。知道切換服務商時要一起換金鑰、網址和模型。
- [ ] `check`、`Bot connected`、`/menagerie help` 依序成功。`ask` 收到符合問題的私人回答，我也核對了本機計數和服務商用量。
- [ ] 我會停機、重開並重查 `help`。在其他成員加入前，我會告知傳送哪些資料、送去哪裡和如何限制成本。
- [ ] 我把 `.env`、角色文字、資料庫和所有備份留在私人目錄。遮罩只能防止畫面直接顯示金鑰，檔案仍可能含明文。`reset` 不會刪除 Discord 或服務商的留存資料。

**需要求助時**，只附作業系統、Python 與 Mena 版本、最後成功的步驟和已遮蔽的錯誤類型。先裁掉帳號、頭像、所有 ID、Account ID 網址、金鑰、終端使用者路徑、問題及回覆內容。不要傳整張設定畫面、`.env`、備份或原始日誌。

**如果金鑰外洩**，先停機。在 Discord 的 Bot 頁按 Reset Token，或到[供應商管理頁撤銷／輪替](FREE-PROVIDERS.zh-TW.md)對應金鑰。舊值失效後再更新精靈、查異常用量與帳單、儲存並重啟。刪掉公開訊息本身無法讓舊金鑰失效。

---

### 文件適用範圍

- 2026-12-18 按 [Python 虛擬環境](https://docs.python.org/3/library/venv.html)、[Tk](https://docs.python.org/3/library/tkinter.html)、[pip 封存檔安裝](https://pip.pypa.io/en/stable/cli/pip_install/) 與本版 [CLI](../src/botmenagerie/cli.py)、[設定精靈](../src/botmenagerie/setup_wizard.py)、[設定模板](../src/botmenagerie/setup_template.env)、[用量說明](USAGE-ACCOUNTING.md) 核對。Python 與 pip 的版本化頁面按本次查閱版本記錄，未逐頁確認更新日期。
- 三張定位圖來自 [2026-12-17 Windows 隔離驗收](acceptance/windows-2026-12-17/WINDOWS-ACCEPTANCE.md)，使用虛構資料。這是既有版面的操作參考。最新 [Linux/Xvfb 與封裝驗收](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7831531631) 另有紀錄。尚缺這份教材在乾淨 Windows／macOS、全新帳號與實際免費回覆的完整走查。
- [回到 README](../README.md) · [設定與備份細節](SETUP-PROMPT.md) · [英文起步](QUICKSTART.en.md)
