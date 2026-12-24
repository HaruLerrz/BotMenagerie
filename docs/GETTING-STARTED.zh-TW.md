# 從零開始，讓 Discord 裡的第一隻 Bot 回你一句話

這次只練習一件事，讓機器人在私人測試頻道替綠色的貓取個名字，並讓回覆只顯示給你。先核對回答的可見範圍，再送出第一個問題。

本篇使用 **BotMenagerie v0.3.2 發行候選**（以下簡稱 Mena）。一般使用者請先依 [v0.3.1 入門](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/GETTING-STARTED.zh-TW.md)安裝[正式版](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1)。候選版僅供[本機離線驗收](release-0.3.2/README.md)，使用同一提交的附件與校驗值，請勿連線。下方的 v0.3.2 下載與上線步驟留待該版在 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 列出後使用。

已經有 `.env` 的使用者請直接看[更新與切回](WINDOWS-UPDATE.md#protect)。不要重做初始化。

**先認識回答的可見範圍。** v0.3.2 的 `ask` 只認 `public`。私人選 `public=False`，公開選 `public=True`。省略依 `PUBLIC_DEFAULT`，**出廠公開**。舊 `private=True` 只供辨認 v0.2.0。換版或切回後，獲准連線時要[逐伺服器核對同步](WINDOWS-UPDATE.md#sync)，重開表單，欄位不符先取消。私人只限制 Discord 顯示，供應商仍可能收到內容。

**這台電腦已有 Mena？** 請先看[更新、同版重裝與切回](WINDOWS-UPDATE.md)，保留原本的 `.env`、角色、用量資料和 Python 環境。已有帳號不用重新申請。**第一次安裝**才跟著下方從頭做。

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

做完這一節，你會有一個暫時離線的 Bot、只供它登入的 Bot Token，以及三個稍後填入精靈的數字 ID。請用電腦版或網頁版，先用只有自己的測試伺服器。若想對照繁中畫面，可從左下角齒輪進入「使用者設定」，選[語言（Language）](https://support.discord.com/hc/zh-tw/articles/216406447)，切到繁體中文。

> **讀圖方式**　Discord 用戶端名稱依官方繁中圖解。開發者入口網站已確認的四個繁中名稱附英文對照。其餘只列英文的按鈕是**英文介面名稱，繁中顯示名稱尚待確認**。請依所在區塊與用途尋找，無須更換整台電腦的語言。

### 建立測試空間

1. 已有 Discord 帳號可直接登入。新使用者先確認符合[所在地的年齡要求](https://support.discord.com/hc/zh-tw/articles/360040724612)。開啟 [Discord 登入頁](https://discord.com/login)，點「註冊」（Register），依[註冊圖解](https://support.discord.com/hc/zh-tw/articles/31676852332439)填資料。到信箱完成驗證，若要求手機或其他驗證，依[官方帳號驗證說明](https://support.discord.com/hc/zh-tw/articles/6181726888215)操作。
2. 左側伺服器清單往下找「新增伺服器」的 **＋** → **建立自己的（Create My Own）**。選好友用途或略過分類，取名「Mena 練習室」，按 **建立（Create）**。先不用邀請其他人。[建立伺服器圖解](https://support.discord.com/hc/zh-tw/articles/204849977)
3. 在「文字頻道」旁按 **＋**，選一般文字類型（英文 **Text**），名稱填 `mena-test`，按 **建立頻道（Create Channel）**。看到 **#mena-test** 就完成了。若已經有一般文字頻道，也可以直接用它，後續都選同一個。先避開討論串、論壇及語音頻道。[頻道清單圖解](https://support.discord.com/hc/zh-tw/articles/4412085582359)

### 複製三個 ID

按左下角齒輪，依序選 **使用者設定（User Settings）→ 進階（Advanced）→ 開發者模式（Developer Mode）**。打開開關後關閉設定。回到測試伺服器，用滑鼠右鍵分別複製，分開保存在本機。[三種 ID 的官方繁中圖解](https://support.discord.com/hc/zh-tw/articles/206346498)

| 在哪裡按右鍵 | 選哪一項 | 之後填在哪裡 |
| --- | --- | --- |
| 成員列表裡你自己的名字 | 複製使用者 ID（Copy User ID） | `OWNER_USER_ID`，授權你本人管理 Mena |
| 左側「Mena 練習室」伺服器圖示 | 複製伺服器 ID（Copy Server ID） | Guild 設定的伺服器 ID |
| **#mena-test** 頻道名稱 | 複製頻道 ID（Copy Channel ID） | `single` 模式唯一的頻道 ID |

保留完整數字，別加 `#`、`@` 或空格。不要用試算表轉存長數字，尾數可能被改掉。Owner 請填自己的 ID，填成 Bot 或 Application 的 ID 會讓「限本人」驗收失敗。

### 建立 Application，保管 Bot Token

1. 以同一帳號登入 [Discord Developer Portal](https://discord.com/developers/applications)。在應用程式清單找 **New Application**，取名如 `MenaPractice`，閱讀並同意適用條款後按 **Create**。[官方建立應用程式圖解](https://docs.discord.com/developers/quick-start/getting-started)
2. 開啟 **一般資訊（General Information）**。**應用程式 ID（Application ID）** 辨識這個應用程式。這一步只用它核對你開的是哪個應用程式，不用複製到 Mena。新建應用已附機器人帳號。
3. 左側點 **機器人（Bot）**，在 **Token** 區找 **Reset Token**。這會使舊金鑰失效，**只對剛建立的測試 Bot 操作**。若要求雙重驗證，只在 Discord 官方頁面完成。[重設 Token 圖解](https://support-dev.discord.com/hc/en-us/articles/6470840524311-Why-can-t-I-copy-my-bot-s-token)
4. 立即把新 Token 存進自己的密碼管理器，稍後填入精靈的 `DISCORD_TOKEN`。離開後通常無法再看原值。**不要傳給任何人、貼進聊天、指令列、GitHub 或截圖。** 若外洩，先停機，立刻重設，再更新精靈、儲存並重新啟動。
5. 往下找 **Privileged Gateway Intents**。三項特權開關（成員、上線狀態、訊息內容）全部維持關閉。這次只用斜線指令，Mena 的 `MESSAGE_CONTENT_INTENT` 也維持 `false`。

Mena 透過 [Discord Gateway 接收互動](https://docs.discord.com/developers/interactions/receiving-and-responding)。在「一般資訊」保持 **Interactions Endpoint URL** 空白。讀官方範例時，略過建網站、開連接埠、安裝 JavaScript 工具與設定 HTTP 端點的部分。Application ID、Public Key、Client Secret 都不能當作 Bot Token。

### 安裝到伺服器

同一個應用程式左側點 **安裝（Installation）**。下表左欄是英文介面名稱。依[官方安裝圖解](https://docs.discord.com/developers/quick-start/getting-started#adding-scopes-and-bot-permissions)由上往下找，這次只需要安裝到伺服器。

| 畫面區域（英文） | 操作與核對方式 |
| --- | --- |
| Installation Contexts | 勾選 **Guild Install**，讓應用能安裝到伺服器。此教學可不選 User Install。 |
| Install Link | 選 **Discord Provided Link**。確認出現預設安裝設定。 |
| Default Install Settings → Guild Install → Scopes | 在伺服器那一區選 OAuth2 範圍 `bot` 和 `applications.commands`。選完 `bot` 才會出現機器人的權限欄。 |
| Permissions | 第一次僅要求看頻道與傳送訊息（`VIEW_CHANNEL`、`SEND_MESSAGES`）。英文權限清單找 **View Channels**、**Send Messages**。下節有 Discord 繁中對照。請勿選 Administrator、管理伺服器或管理身分組。 |
| Save Changes | 有變更提示就先儲存。回到 **Install Link**，複製網址，在瀏覽器開啟。 |

選擇新增到伺服器（英文 **Add to server**）。如果只有一種安裝方式，可能直接進入選伺服器的步驟。選「Mena 練習室」，核對權限，再按 **授權（Authorize）**。只用 **Add to my apps** 會裝到個人帳號。找不到伺服器時，確認登入的個人帳號是伺服器擁有者或有「管理伺服器」權限。[邀請與授權圖解](https://support.discord.com/hc/zh-tw/articles/21334461140375)

**檢查點**　打開伺服器成員列表，找剛建立的機器人。也能到 **伺服器設定 → 整合** 的[機器人與應用程式清單](https://support.discord.com/hc/zh-tw/articles/360045093012)查看。**此時離線是正常的。** 稍後 Mena 啟動才會登入 Discord，為設定中的伺服器同步斜線指令。請在指定頻道使用，Mena 不處理私訊。私人選項只控制 Discord 回覆的可見性，問題仍會送到你選的 AI 服務。

### 權限不夠時，先找出是哪個功能

**首次只做文字提問，可以直接往下讀。** 若無法使用，右鍵 **#mena-test → 編輯頻道（Edit Channel）→ 權限（Permissions）**。檢查 Bot 和你在該頻道的 **檢視頻道（View Channel）** 與 **傳送訊息（Send Messages）**。你本人還要有 **使用應用程式指令（Use Application Commands）**。頻道設定可能覆寫伺服器的身分組權限。[編輯頻道圖解](https://support.discord.com/hc/zh-tw/articles/206029707) · [繁中權限表](https://support.discord.com/hc/zh-tw/articles/10543994968087)

Discord 管理頻道能見度和成員權限。Mena 的 `single` 只比對指定伺服器與頻道，再檢查誰能提問，不會替你更改 Discord 權限。若啟用討論串，符合條件的子討論串也能沿用該頻道。第一次請在精靈設 `allow_members=false` 和 `THREADS_ENABLED=false`，並先保持測試伺服器只有你一位使用者。

| 之後想用的功能 | 需要再確認的項目 |
| --- | --- |
| 引用同頻道舊訊息 | 啟用 `REPLY_CONTEXT_ENABLED`，你與 Bot 都要能檢視頻道、讀取訊息歷史記錄（Read Message History）。只會納入可讀取的內容。 |
| 在討論串問答 | 啟用 `THREADS_ENABLED`，雙方都要能檢視頻道、在討論串中傳送訊息（Send Messages in Threads）。Bot 還要能讀取訊息歷史記錄。私人討論串請先加入雙方。 |
| Bot 傳送檔案，如長文、JSON 或 CSV | 只在需要的頻道授予 Bot **附加檔案（Attach Files）**。 |
| 直接回覆 Bot 且不標註它 | 先確認雙方可讀取原訊息。確有需要才到「機器人（Bot）」開啟 **Message Content Intent**，按提示儲存或申請核准。設定 `MESSAGE_CONTENT_INTENT=true` 和 `REPLY_TO_BOT_ENABLED=true`，儲存並重新啟動。斜線指令不必開啟。 |

<details>
<summary>Discord 來源與查核日期</summary>

2026-12-19 複核上述 Discord 官方文件、[Gateway 意圖](https://docs.discord.com/developers/events/gateway#message-content-intent)與[權限定義](https://docs.discord.com/developers/topics/permissions)。繁中說明中心所示更新日包括建立伺服器 2024-09-10、複製 ID 2025-04-16、註冊 2025-12-08、整合 2026-06-18、頻道權限 2026-07-14。英文 Token 圖解標示 2025-05-27。開發者文件未見各頁更新日。

入口網站的「一般資訊」「應用程式 ID」「機器人」「安裝」有當日繁中畫面核對紀錄。用戶端與網頁各自有語系及版本差異，本篇未以新帳號登入逐頁驗證。

Mena 行為依據為 [Discord 連線、指令與訊息處理](../src/botmenagerie/discord_bot.py)、[頻道政策](../src/botmenagerie/channel_policy.py)、[討論串與引用權限](../src/botmenagerie/routing.py)及[設定範本](../src/botmenagerie/setup_template.env)。

</details>

<a name="provider"></a>

## 取得 AI 金鑰，先設好停損點

**主線用 Cloudflare Workers AI。** 這裡只需要帳號、Account ID 和一把專用 API Token。Mena 會直接連線相容 API，無須註冊網域、建立 Worker 或 AI Gateway。

1. 開啟 [Cloudflare 儀表板](https://dash.cloudflare.com/)，用本人信箱註冊並驗證，登入後選自己的帳戶。依[免費資格與付款檢查](FREE-PROVIDERS.zh-TW.md#cloudflare-workers-ai-主線)確認 Workers 方案為 **Free**，查看目前用量。以下控制台按鈕均為**英文介面名稱，繁中顯示名稱尚待確認**。
2. 到 **Workers AI → Use REST API**。找不到入口可從[官方 REST 步驟](https://developers.cloudflare.com/workers-ai/get-started/rest-api/)的 **Go to Workers AI** 進入。先選 **Create a Workers AI API Token**，檢查預填的權限與範圍，只允許本次帳戶的 Workers AI **Read** 和 **Edit**。按 **Create API Token → Copy API Token**，存入密碼管理器。不要使用 Global API Key。
3. 在同一頁的 **Get Account ID** 區塊，複製 **Account ID**。也能在正確帳戶按 Ctrl+K（Mac 用 ⌘K），搜尋 `Copy account ID`。[官方圖解](https://developers.cloudflare.com/fundamentals/account/find-account-and-zone-ids/)示範了位置。這個值稍後用來組出 API 網址。
4. 確認控制台仍有 [GLM-4.7-Flash](https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/) 且在可用額度內。先不執行官方範例的 API 請求。把第一次額度留給 Discord 裡的練習。

**檢查點**　手上應有兩把不同的秘密（Discord Bot Token、Cloudflare API Token），以及 Cloudflare Account ID。若拿不到免費資格，先查[備援 Groq 的適用條件與金鑰流程](FREE-PROVIDERS.zh-TW.md#groq-備援)。Groq 路線使用 Discord Bot Token 和 Groq 金鑰，不用 Cloudflare 帳號。兩條路都不符合時，可以先安裝程式，完成 `init --apply` 後停下，等取得金鑰再設定。

<a name="install"></a>

## 在電腦上安裝 Mena

以下只選一種作業系統，在**空白資料夾**安裝。每次貼一行，確認成功再貼下一行。若終端機顯示錯誤就停下來看[排錯](#trouble)。安裝時不需要貼上任何金鑰。

### Windows 主線

推薦使用 Windows ZIP。不要同時做兩種安裝。若要手動安裝 wheel 或 sdist，依[下載校驗與手動安裝](WINDOWS-UPDATE.md#manual)完成 B、C，初始化一次，再回到[開啟精靈](#open-wizard)。

本文的 `3.12` 是離線走查使用的版本系列。連線前請選用仍獲安全更新的 Python 3.11 以上版本，並確認包含 Tk。若採用其他版本，請把下文 `py` 指令中的 `3.12` 一起換成所選版本。更新 pip 不會更新 Python 本身。詳見[主機版本注意事項](READINESS-2026-12-19.md)。

1. 到 [Python 官方 Windows 下載頁](https://www.python.org/downloads/windows/) 取得 **Python Install Manager**。安裝後，從開始功能表搜尋 **PowerShell**，用一般使用者身分開啟。已安裝所選版本可直接檢查。若使用新的安裝管理器，安裝指定版本的指令格式是 `py install 3.12`，請換成所選版本。[安裝管理器說明](https://docs.python.org/3/using/windows.html)
2. 輸入以下兩行。第一行應顯示 `Python 3.12.x`。第二行應出現小視窗，確認後關掉。這是 Tk，設定精靈會用它顯示操作畫面。

```powershell
py -3.12 --version
py -3.12 -m tkinter
```

3. 在不會同步到雲端的私人位置準備同層資料夾。以下以 `$HOME` 示範。`MenaFiles` 放下載檔，`MenaFirst` 保留給設定、角色、用量與環境。任何同名資料夾已存在就先停下，請勿覆蓋。

```powershell
Set-Location -LiteralPath $HOME
New-Item -ItemType Directory -Path MenaFirst -ErrorAction Stop
New-Item -ItemType Directory -Path MenaFiles -ErrorAction Stop
Set-Location -LiteralPath MenaFiles
```

4. 正式發布後，從 v0.3.2 專頁下載 `BotMenagerie-0.3.2-Windows.zip` 與 `SHA256SUMS` 到 `MenaFiles`。照[校驗與解壓](WINDOWS-UPDATE.md#kit)執行兩個程式區塊，確認 `Verified` 並得到同層的 `MenaKit`。仍在 `MenaFiles` 時執行下列兩行。若已依表格執行 `new`，不用再做一次。

```powershell
Set-Location -LiteralPath ..\MenaFirst
py -3.12 -I -B ..\MenaKit\install.py new
```

**檢查點**　安裝器已在 `MenaFirst` 建立 `.venv-0.3.2`、`.env` 及 `persona.txt`，不要再執行 `init`。按[步驟 C](WINDOWS-UPDATE.md#identity)核對兩個 `0.3.2`、套件路徑與兩份模組雜湊。這時仍未啟動 Bot。若校驗失敗，立即停止，不可自訂新值或跳過驗證。

<a name="open-wizard"></a>

5. 在同一個 PowerShell 視窗啟動精靈。視窗開著時終端機會等待，這是正常現象。

```powershell
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard gui
```

若無法開啟 GUI，先關閉任何仍在執行的精靈，再從同一個資料夾啟動英文 TUI。操作方式見本節下方「沒有桌面」的選單說明。

```powershell
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard tui
```

<details>
<summary>macOS 或 Linux 有桌面環境</summary>

確認 `python3 --version` 為 3.11 以上。macOS 可用 [Python 官方安裝程式](https://www.python.org/downloads/macos/)。Ubuntu 若缺元件，在自己管理的電腦上透過系統套件管理器安裝 `python3-venv`、`python3-tk`（部分發行版須配對 Python 版本，例如 `python3.12-venv`）。`python3 -m tkinter` 應能顯示小視窗。關閉它後執行下列指令。資料夾已存在就先停，不要重做初始化。

將同版專頁上的 `botmenagerie-0.3.2-py3-none-any.whl` 下載到 `$HOME/MenaFiles`。每次執行一行，任何錯誤就停。看到 `Wheel SHA-256` 請輸入發行頁的 **wheel** 摘要。初始化前依[步驟 C](WINDOWS-UPDATE.md#identity)比對版號、該環境下的套件路徑與模組雜湊。

```sh
mkdir -m 700 "$HOME/MenaFirst"
cd "$HOME/MenaFirst"
python3 -m venv .venv-0.3.2
.venv-0.3.2/bin/python -m pip install --only-binary=:all: "pip>=26.3.1"
.venv-0.3.2/bin/python -I -B -c 'from pathlib import Path; import hashlib, re; h=input("Wheel SHA-256: ").strip().lower(); f=Path("../MenaFiles/botmenagerie-0.3.2-py3-none-any.whl"); raise SystemExit(0 if re.fullmatch("[0-9a-f]{64}",h) and hashlib.sha256(f.read_bytes()).hexdigest()==h else "STOP: wheel mismatch")'
.venv-0.3.2/bin/python -m pip install ../MenaFiles/botmenagerie-0.3.2-py3-none-any.whl
.venv-0.3.2/bin/python -m pip check
.venv-0.3.2/bin/python -m pip show botmenagerie
.venv-0.3.2/bin/python -I -B -c "import botmenagerie as b; from pathlib import Path; from importlib.metadata import version; from hashlib import sha256; from botmenagerie import page_text as p, setup_wizard as w; print(version('botmenagerie'), b.__version__, p.__file__); print(*(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (p,w)), sep=chr(10))"
.venv-0.3.2/bin/botmenagerie init --apply
.venv-0.3.2/bin/python -m botmenagerie.setup_wizard gui
```

後續把 `.\.venv-0.3.2\Scripts\botmenagerie.exe` 換成 `.venv-0.3.2/bin/botmenagerie`。不需要 sudo 啟動 Bot。

</details>

<details>
<summary>沒有桌面或透過 SSH，改用英文 TUI 選單與 CLI</summary>

沿用 Linux 步驟，略過 Tk 視窗和最後一行 GUI。使用自己信任的互動終端，在同一個設定目錄執行這行指令。

```sh
.venv-0.3.2/bin/python -m botmenagerie.setup_wizard tui
```

看下一節的欄位表，輸入欄位前的號碼來編輯。金鑰欄使用隱藏輸入。若出現無法隱藏輸入的警告就停止。其他欄位可能含帳戶網址或 ID，請勿分享終端畫面。

1. 選 `g` 再選 `a`。依序填伺服器 ID、`single`、頻道 ID、`N`、`0`，提醒頻道按 Enter 留空。暫存後自動回主選單，這時 `b` 是回復 `.env`，不用按它。
2. 選 `r` 填服務商、模型和 URL。另用 `API_KEY` 的號碼填金鑰。**`r` 裡直接按 Enter 代表沿用舊值**。要清除 URL 請用 `BASE_URL` 的欄位號碼改成空白。
3. 填完下節的其餘欄位，按 `v` 驗證。看到 `Configuration valid`，按 `s` 後輸入 `y` 儲存，再按 `q` 離開。

要編輯角色可用 `p → e`，輸入完整替換文字，另起一行輸入 `.save` 再確認。離開 TUI 後可以用下列 CLI 查本機狀態。`list` 顯示哪些欄位已有值，不代表值有效。請勿將輸出整份貼到公眾頻道。

```sh
.venv-0.3.2/bin/python -m botmenagerie.setup_wizard list
.venv-0.3.2/bin/python -m botmenagerie.setup_wizard check
.venv-0.3.2/bin/botmenagerie check
```

完成下節設定，確認金鑰、額度及權限後，才用 `.venv-0.3.2/bin/botmenagerie run` 連線。關閉終端或中斷 SSH 可能讓程式停止。

</details>

<a name="wizard"></a>

## 用設定精靈填好第一個角色

此版原始碼的精靈有 **77 欄**，第一次只填以下各項。主視窗標題為「BotMenagerie｜機器人設定」，預設繁體中文。用「語言 / Language」可切換 English，儲存後下次生效。從上方「設定類別」（Category）換頁，在右邊捲動就能看到下方欄位。`true` 表示開，`false` 表示關。剛開始先用內建角色，讓自己在 **#mena-test** 成功問一句。

### 登入與識別

![Windows 精靈的登入與識別頁，右側有編輯伺服器，底部有儲存及驗證](acceptance/windows-2026-12-17/screenshots/01-mena-first-run-zh.jpg)

*圖一是既有 Windows 隔離環境的定位圖，拍攝時還沒初始化。看最上方語言，以及 `GUILDS_JSON` 右邊的「編輯伺服器」。正常完成初始化後不應出現圖底的 Prompt 缺檔提示。*

| 欄位 | 第一次怎麼填 |
| --- | --- |
| `DISCORD_TOKEN` | 點進欄位，按 Ctrl+A 或用滑鼠選取整欄。確認選取完整後再貼上 Discord Bot Token。預設佔位也顯示星號，不能憑星號判斷已填好。 |
| `OWNER_USER_ID` | 把 `0` 換成你自己的數字 ID。 |
| `BOT_NAME` | 先保留 `Menagerie`。它指定 Mena 的正式自稱。Discord 的帳號名稱或伺服器暱稱需在 Discord 另改。 |
| `COMMAND_GROUP` | 保留 `menagerie`，不要加斜線。若改為 `garden`，後續就要選 `/garden ask`。 |
| `PROMPT_FILE` | 保留 `persona.txt`。先不要改檔名。 |
| `GUILDS_JSON` | 點右側「編輯伺服器」。不必手動輸入 JSON。 |

### 讓 Bot 只接受你在一個頻道的提問

> [!WARNING]
> 圖二只示範欄位位置，合成範例開放成員。這次要設為 **`false`（僅擁有者）**，清單最後一欄要顯示 **否**。請勿照抄圖中的數字或選項。

![Windows 隔離測試的伺服器編輯器。圖中為合成成員模式，本次請選僅擁有者](acceptance/windows-2026-12-17/screenshots/22-mena-guild-zh.jpg)

*圖二的編輯欄位在清單下方，小視窗可捲動。*

1. **伺服器 ID** 貼上「Mena 練習室」的 ID，**頻道政策** 選 `single`。
2. **頻道 ID（以逗號分隔）** 只貼上 **#mena-test** 的 ID。**允許成員（false＝僅擁有者）** 選 `false`，**允許的身分組 ID（0＝不限角色）** 填 `0`，**提醒用頻道 ID（可留空）** 留空。
3. 按 **暫存新增／更新**。確認上方清單只有一列，頻道政策為 `single`、頻道數為 `1`、允許成員為「否」。同一伺服器若填錯頻道，選取原列修正後再按一次暫存。若填錯伺服器 ID，先選取錯誤列按 **暫存移除** 並確認，再新增正確的一列。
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

以下是**首次試跑**的手動建議。出廠 `PUBLIC_DEFAULT=true`，第一次先改為 `false`。只問短文字，關閉進階能力。之後再看[出廠、試跑、日常設定對照](CONFIGURATION.md#daily)。

| 設定類別 | 要改的欄位 | 原因 |
| --- | --- | --- |
| Discord 互動 | `PUBLIC_DEFAULT=false`、`ABOUT_PUBLIC=false`、`MESSAGE_CONTENT_INTENT=false`、`REPLY_TO_BOT_ENABLED=false` | 斜線提問預設限本人看見，無須開完整訊息內容權限。直接提及 Bot 仍可能公開回覆，練習請只用斜線。 |
| Discord 互動 | `THREADS_ENABLED=false`、`REPLY_CONTEXT_ENABLED=false`、`WRONG_CHANNEL_HINT_ENABLED=false` | 先限原頻道，不帶引用內容，不在其他頻道提示。 |
| 模型與服務 | `MAX_OUTPUT_TOKENS=2048` | 限制每次輸出，太低可能在產生可見文字前就用完。 |
| 額度與記憶 | `USER_DAILY_LIMIT=3`、`GROUP_DAILY_LIMIT=3` | 每人和整個服務各限每天 3 次嘗試。`0` 代表該項不限次，失敗也可能已計入。 |
| 額度與記憶 | `TIMEZONE=UTC` | 先和 `usage_stats` 的統計日一致。日常可改 `Asia/Taipei`，本機次數在臺灣午夜重置。供應商另有規則。 |
| 進階能力 | `EXTRA_ENABLED=false`、`HISTORY_ENABLED=false`、`JSON_ENABLED=false`、`URL_READ_ENABLED=false` | 先不用加值功能或本機對話記憶。問題與角色指示仍會送給供應商。 |
| 進階能力 | `SEARCH_ENABLED`、`ATTACHMENTS_ENABLED`、`YOUTUBE_ENABLED`、`LOCAL_TOOLS_ENABLED`、`AUTO_SEARCH_TOOL_ENABLED`、`ONEMIN_INTERACTIVE_ENABLED`、`ONEMIN_MODEL_CHECK_ENABLED` 都設 `false` | 開回總開關前能逐項確認，不連帶開啟搜尋、檔案、影片、互動工具與模型清單檢查。 |

這些次數限制無法設定供應商的付款上限。請在供應商控制台確認方案，**不要為排除錯誤而開通計費**。

### 先儲存設定，再決定要不要改角色

1. 按主視窗底部 **驗證**。看到「本機檔案與草稿驗證通過。」再按 **儲存**，核對要變更的欄位名稱，按 **確定**。
2. 看見「已儲存；未啟動服務。」代表 `.env` 已寫入。右上角的語言選單也要經過這次儲存才會記住。若關閉時詢問捨棄變更，按「取消」會留在原視窗，可回去儲存。
3. **初次建議直接關閉精靈，跳到[讓 Bot 上線](#reply)。** 如果想先試角色，請在「角色 Prompt」的文字框加入「請用繁體中文，每次用一句話回答。」按 **預覽** 看實際內容，再按 **儲存並備份 → 確定**。主視窗「儲存」只負責設定，Prompt 必須另外儲存。回到 Discord 前啟動 Mena。

![英文模式的 Prompt 預覽，顯示角色文字及最後加入的正式名稱](acceptance/windows-2026-12-17/screenshots/25-mena-prompt-preview-en.jpg)

*圖三使用虛構角色。預覽會展開 `{{BOT_NAME}}` 並附上正式名稱。只按「產生草稿」「預覽」或「匯出草稿」不會替換使用中的角色。*

**兩個名稱不同時**，精靈和實際請求都只展開 `{{BOT_NAME}}`，再把以 `BOT_NAME` 自稱的指示附在角色文字後。其他文字、笑話和程式片段仍然保留。請主動刪掉與正式名稱衝突的角色指示，模型仍有可能答錯。不要把密碼、私人對話或金鑰放進角色文字。

<a name="reply"></a>

## 讓 Bot 上線，確認第一則回答

### 先做本機檢查

關閉已儲存的精靈，回到原本的 PowerShell。若另開視窗，先執行 `Set-Location -LiteralPath "$HOME\MenaFirst"`。

```powershell
.\.venv-0.3.2\Scripts\botmenagerie.exe check
```

請在將用來執行 `run` 的資料夾和環境執行 `check`。同名程序環境變數優先於精靈儲存的檔案。看到 `Configuration OK` 才繼續。這一步只驗證本機設定格式、檔案和文字處理。相容端點也支援無金鑰的本地服務，所以即使通過，仍要確認 Cloudflare 的 `API_KEY` 真的填好。

### 再連線

以下是 Windows 指令。若使用 macOS 或 Linux，請改用 `.venv-0.3.2/bin/botmenagerie run`。

```powershell
.\.venv-0.3.2\Scripts\botmenagerie.exe run
```


保持視窗開著。看到 `Bot connected` 後回 Discord。不要同時開兩個 `run`。若變更過指令群組，將以下 `menagerie` 換成自己的 `COMMAND_GROUP`。先逐伺服器確認同步，重開 `ask`。**只在表單有 `public` 且可選 `False` 時繼續**，不符就取消。請勿直接提及 Bot，該路徑會公開。

| 順序 | 在 **#mena-test** 的輸入框怎麼做 | 成功時看到什麼 |
| --- | --- | --- |
| 1 | 打 `/`，選自己的 Bot，依序用 `/menagerie help` 和 `/menagerie about` | 前者顯示說明，後者的「明示讀取網址」應為「停用」。兩步都不請 AI 生成。 |
| 2 | 選 `/menagerie usage` | 顯示本機今日提問計數，記下目前數字。 |
| 3 | 確認供應商仍有免費額度，選 `/menagerie ask` | 看到必填的 `question` 及其他選項。 |
| 4 | `question` 填「請幫一隻綠色的貓取一個名字，只回兩個字。」選 `public=False`。再選 `web=off`（不搜尋）。`read_links` 留空或選 `False`，不勾 `json_output`，不附檔，按 Enter 一次 | 思考提示後出現回答。只看到提示、錯誤或用量增加，都還不算收到答案。 |
| 5 | 再查 `/menagerie usage`，擁有者可查 `/menagerie usage_stats`。另開[服務商用量頁](FREE-PROVIDERS.zh-TW.md#送出第一句之前) | 全新設定成功問一次通常從 `0/3` 變 `1/3`。本機次數、API 統計和實際額度要分開看。未提供的 token 數不能當成零。 |

`ask` 裡看見 `read_links` 選項代表指令已登錄。實際開關看 `about`。明示取文需要 `EXTRA_ENABLED=true`、`URL_READ_ENABLED=true` 且服務支援文字。模型自行選擇網址還要支援指定工具。第一次回覆維持關閉，日後再看[網址讀取與限制](PUBLIC-LINKS.md)。私人回答只限制 Discord 顯示，Discord 與供應商仍會依各自政策處理內容。

<a id="next"></a>
### 第一次成功後，怎麼換一種問法

試跑設定關閉了進階功能。先看[出廠與試跑差異](CONFIGURATION.md#daily)，確認費用和模型支援，再由擁有者調整需要的項目，儲存、執行 `check`，經授權重啟後用 `about` 查能力。這裡的 Cloudflare 文字範例無法直接使用內建搜尋或 YouTube。

- **繼續私聊**　每次選 `/menagerie ask` 的 `public=False`。想接續對話要開啟記憶。直接 @ Bot 或回覆訊息會公開，請勿拿來接續私人提問。`/menagerie reset` 會一起清掉本人在這個頻道或串的公開及私人本機對話。
- **帶資料提問**　比對兩份檔案用 `attachment` 和 `attachment2`。讀指定網頁另開一次，選 `read_links=true`、`web=off`。追問時重新提供檔案或網址。若要向供應商要求搜尋，另選支援的設定並在表單選 `web=on`。見[提問實例、JSON 下載與用量](CONFIGURATION.md#ask-zh)。

### 怎麼核對影片回答

若 `about` 顯示支援 YouTube，可在 `ask` 一次詢問最多三片，不勾選網頁取文。一般網頁網址請分開問。先看逐片的「已取得逐字稿」、「本次未取得」或「未確認」。取得片段不代表有全文。說明欄引文與章節會另列，過長時請看原說明。有原文時間碼時可跳轉核對前後文與更正。沒有可靠引文時可以沒有連結。模型的回覆另列為未核實。影片回合不存入本機記憶，啟用引用且可讀時，回覆只引用該頁正文。追問影片請再提供網址。[資料來源、選用查詢與隱私](YOUTUBE.md)

長文轉檔、JSON 和 CSV 都需要 Bot 有「附加檔案」權限。若附件或後續頁傳送失敗，之前的頁面可能仍看得見，但普通對話不會記住未送達的答案。先查 `usage` 再決定是否重問。

### 停止、重開與練習

- 按 **Ctrl+C** 停止，等到 PowerShell 提示字回來再關視窗。Bot 會下線。
- 下次開 PowerShell，執行 `Set-Location -LiteralPath "$HOME\MenaFirst"`，重做 `check` 和 `run`。只用 `/menagerie help` 就能確認重新連線，無須再花一次模型額度。
- **可選練習**　停機後重開精靈，改角色並「儲存並備份」，重新啟動。確認尚有額度才再問一句。若想撤銷，先停機，進「角色 Prompt → 回復 Prompt」，選正確的目標與版本、檢視差異、繼續回復並確認。切換選取後須重新看差異。回復完成後再重啟。[備份與救援](SETUP-PROMPT.md)
- 個人電腦睡眠、斷網或程式停止時，Bot 不能持續服務。需要 24 小時運作再讀 [VPS 與 Docker 部署](DEPLOY.md)。主機、儲存、電費和網路成本另計。

<a name="trouble"></a>

## 卡住時，從最後成功的一步往下找

**先停下連續重試。** 只有在確定是哪一關失敗後才改那一項。需要重新編輯時，先用 Ctrl+C 停止 Mena，在原設定資料夾重新開啟精靈，儲存後再做 `check`、`run`。不要重做 `init --apply`。

### 第一關　打不開精靈或本機驗證沒通過

| 看到什麼 | 先做哪一件事 |
| --- | --- |
| PowerShell 找不到 `py` 或版本不符 | 重開 PowerShell，檢查 `py -3.12 --version`。舊版啟動器若不認得 `py install`，從[官方入口](https://www.python.org/downloads/windows/)確認安裝管理器及執行環境。 |
| 找不到專用環境或 `botmenagerie` | 用 `Set-Location -LiteralPath "$HOME\MenaFirst"` 回到原資料夾。執行 `Get-ChildItem -Force -Name` 核對路徑，用上方完整的相對路徑。免啟用 `Activate.ps1`。若曾切版，依[版本核對](WINDOWS-UPDATE.md#identity)辨識啟動檔。 |
| 找不到 Tk 或沒顯示畫面 | 用 `py -3.12 -m tkinter` 檢查 Tcl/Tk。精靈的錯誤提示提供 `python -m botmenagerie.setup_wizard tui`，Windows 請用[安裝段落](#install)那行帶完整專用路徑的指令。 |
| 找不到 Prompt，或 `Existing .env` | 確認在原設定目錄，`PROMPT_FILE` 指向存在的普通 UTF-8 文字檔，內容非空、最多 64 KiB。若已有 `.env`，先保護備份並找回原角色檔，不刪設定硬闖初始化。 |
| `MODEL`、`OWNER_USER_ID` 或 `GUILDS_JSON` 錯誤 | 取代所有佔位文字與 `0` 的 Owner 值。開「編輯伺服器」，核對兩個 ID 沒填反、`single` 只有一個頻道，先暫存再回主視窗儲存。 |
| 精靈儲存正確，`check` 或上線後仍使用舊值 | 先確認只開了一個 Bot、使用同一個工作目錄。啟動時同名環境變數優先於 `.env`。用乾淨的終端查明變數來源，不要把變數值列印出來。 |

### 第二關　`check` 成功，Discord 卻沒反應

1. **Bot 離線** → 確認 `run` 的視窗還在、電腦沒睡眠，查看是否有 `Bot connected`。若登入失敗，重新核對 Discord 的 Bot Token。若提示不允許的 Intent，先把 `MESSAGE_CONTENT_INTENT` 改回 `false`。不必為第一句開管理員權限。
2. **已上線但找不到指令** → 在正確的伺服器與測試頻道輸入 `/`，核對 `COMMAND_GROUP`、Application、邀請範圍及伺服器 ID。查「整合」權限與「使用應用程式指令」。Mena 逐伺服器同步，第一個失敗會中止啟動，後續伺服器失敗會提示 `Additional guild command sync failed` 並繼續。提示只列狀態碼，逐一核對各伺服器，修好授權後重啟。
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
| 角色沒改變 | 檢查 `BOT_NAME`、`PROMPT_FILE`，在「角色 Prompt」按預覽並確認有執行「儲存並備份」。重啟會清除本機對話。只想清除自己在當前頻道的對話可用 `/menagerie reset`。介面語言不保證模型回答語言。 |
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

- 2026-12-19 按 [Python 虛擬環境](https://docs.python.org/3/library/venv.html)、[Tk](https://docs.python.org/3/library/tkinter.html)、[pip 封存檔安裝](https://pip.pypa.io/en/stable/cli/pip_install/) 與當時的 [CLI](../src/botmenagerie/cli.py)、[設定精靈](../src/botmenagerie/setup_wizard.py)、[設定模板](../src/botmenagerie/setup_template.env)、[用量說明](USAGE-ACCOUNTING.md) 核對。Python 與 pip 的版本化頁面按本次查閱版本記錄，未逐頁確認更新日期。
- 三張定位圖來自 2026-12-17 的 Windows 隔離驗收，使用虛構資料。當時已核對精靈中的位置，畫面中的輸入值只作示意。另見 [Linux/Xvfb 與封裝驗收](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7831531631)。
- **歷史走查**　[舊紀錄](READINESS-2026-12-19.md)與[v0.2.0 候選校驗](release-0.2.0/README.md)保留各自版本的模擬結果與固定雜湊。本次請用 [v0.3.2 候選校驗](release-0.3.2/README.md)。
- **v0.2.0 正式版**　[R3 發行回執](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978)記錄 Windows 安裝與既有帳號的一次私人文字回答。此次只給一次額度，從 `0/1` 到 `1/1`，停止重連後仍是 `1/1`。這與本篇的三次練習上限分開。
- **仍待確認**　從全新帳號開始的流程、一般免費資格、最終帳單、真人網址、其他服務商、macOS、Linux、SSH 與容器部署。v0.3.2 使用隔離合成測試，沒有再登入真人服務。
