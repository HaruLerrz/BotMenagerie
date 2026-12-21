# Windows 更新、同版重裝與切回

[English](#english) · [首次安裝](GETTING-STARTED.zh-TW.md#install) · [開啟精靈](SETUP-PROMPT.md) · [送驗紀錄](release-0.2.0/README.md)

**[v0.2.0 正式版](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.2.0)** · [Windows 安裝包](#kit) · [R3 發行回執](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978)。也可用 B 節已核對的 [GitHub 程式 ZIP](https://github.com/HaruLerrz/BotMenagerie/archive/82532fe8f84bed8ec131d56ea619717edd8c1513.zip)。以下正式版指令適用 Windows PowerShell 5.1，逐行執行，有錯就停。

<a id="sync"></a>

## 先辨識程式和指令 / Identify the program and command

| 安裝來源 / Installation | 私人回答 / Only you | 公開回答 / Channel |
| --- | --- | --- |
| 正式版 v0.2.0 Windows ZIP、固定來源 `82532fe` | `private=True` | `private=False` |
| 本分支 R4 原始碼，未發行 | `public=False` | `public=True` |

**換版及切回都要做。** 兩者可能都顯示 `0.2.0`。下方 B、C 的固定來源、套件載入位置與雜湊只用來辨識正式版。R4 另用乾淨環境和可追溯的來源提交或 wheel 雜湊。不要用新版覆蓋原虛擬環境，也不要拿舊雜湊替新版背書。

1. 依 A 停機、關閉自動重啟並私下備份。保留設定目錄和完整帳本。開發候選可在同一設定目錄另建 `.venv-r4`，用該環境的 Python 安裝已核對來源的本機 wheel。**不要重做 `init`**。先跑該環境的 `python -m pip check`、`botmenagerie check`，核對 `PROMPT_FILE`、路由及 `DATA_DIR`。
2. 核准連線後，只啟動選定的一份。啟動時會在每個已設定的伺服器同步。第一個失敗會中止，其他伺服器可能各自失敗。逐一確認 Bot、`COMMAND_GROUP` 和 `help`，重新開啟 `ask` 查看欄位，無需送出問題。
3. 遇到快取、欄位混用或方向不符，先取消。核對執行路徑及該伺服器同步狀態。R4 對未知欄位只私下提示重開，不代為轉換。切回後也要重新同步，保留最新 SQLite，避免重複扣額。

For either direction, stop the first instance, preserve the whole profile and database, and use a separate virtual environment. Compare source and installed path even when version strings match. After authorized startup, check each server and reopen the form without sending a prompt. The first sync failure stops startup. A later guild can fail separately. Cancel on a field mismatch. Do not reset the database when switching back.

## 先選一條路

| 目前狀態 | 下一步 |
| --- | --- |
| 還沒有設定資料夾 | 用[新手安裝](GETTING-STARTED.zh-TW.md#install)，只在空白資料夾初始化一次。 |
| 已有 `.env`，要安裝正式版 | 保留既有環境，依下方 A 到 D 操作。R4 測試另見[辨識與同步](#sync)。 |
| 已安裝 0.2.0，想同版重裝 | 依 A 到 D 操作，把每個 `.venv-0.2.0` 換成 `.venv-0.2.0-b`。保留原本的 `.venv-0.2.0`。 |
| 更新失敗或想切回 | 停止新版程序，跳到 [E](#rollback)。 |

<a name="kit"></a>

## Windows 安裝包

1. 先備妥有安全更新的 Python 3.11 以上、py、venv 及 Tcl/Tk。以下用 3.12 示範。安裝會連線下載相依套件。已有設定請先完成 A，切勿在新資料夾更新。
2. 到 [v0.2.0 發行頁](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.2.0)下載 `BotMenagerie-0.2.0-Windows.zip` 和 `SHA256SUMS`，不要選 GitHub 自動產生的 Source code。在下載目錄執行以下指令。先比對清單本身與發行頁，再比對 ZIP 與清單、發行頁的完整 SHA-256。任一缺漏或不符就停。C 節的原始碼 ZIP 雜湊只適用於 B。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\SHA256SUMS
Get-FileHash -Algorithm SHA256 -LiteralPath .\BotMenagerie-0.2.0-Windows.zip
Get-Content -LiteralPath .\SHA256SUMS
```

3. 核對後解壓到空的 `MenaKit`，確認內有 `install.py`。把安裝包目錄和資料目錄放在同一層，兩者不可互相包含。新裝請另建空的 `MenaFirst`，更新或重裝請回到原有 `.env` 目錄。在資料目錄開啟 PowerShell，**只執行下表一行**。成功後跳過 B，失敗則保留舊環境並依 E 檢查。

| 用途 / Purpose | 指令 / Command |
| --- | --- |
| 新裝並初始化一次 / New | `py -3.12 -I -B ..\MenaKit\install.py new` |
| 更新舊版 / Upgrade | `py -3.12 -I -B ..\MenaKit\install.py upgrade` |
| 同版另裝 / Reinstall | `py -3.12 -I -B ..\MenaKit\install.py reinstall` |

4. 在 C 核對版號、載入位置與兩個 Python 檔案。重裝請在 C 和 D 改用 `.venv-0.2.0-b`。新裝請從同一目錄開啟[設定精靈](SETUP-PROMPT.md)，儲存後再執行 D 的檢查。更新及重裝直接到 D。

## A　停機並保護資料

1. 停止現有服務與精靈。若在 PowerShell 執行，按 Ctrl+C，等提示字回來。若曾設自動重啟，先確認已停下來。同一個 Bot 只能執行一份。這些指令不會替你停機。
2. 以私人方式備份整份設定資料夾，包括隱藏的 `.env`、`.env.private`、其他備份、`PROMPT_FILE` 指定的檔案及完整 `DATA_DIR`。預設為 `persona.txt`、`data`。SQLite 的 `usage.sqlite3` 及可能存在的同名輔助檔都要保留。自訂到別處的資料也要另存。舊虛擬環境請保留在原位，勿搬移、覆寫或上傳。
3. 回到**舊程式原來的工作目錄**開 PowerShell。舊教學預設是 `$HOME\MenaFirst`。檢查下列結果，見到 `True` 才繼續。請確認角色與資料路徑正確，不要把檔案清單貼到公開地方。

```powershell
Test-Path -LiteralPath .\.env -PathType Leaf
Get-ChildItem -Force -Name
py -3.12 --version
```

範例使用 Python 3.12。需要另有可取得安全更新的 Python 3.11 以上、py 啟動器和 venv，視窗還需要 Tcl/Tk。選用其他版本時請一併替換 `3.12`。安裝會向可信的套件來源取得安裝工具、建置工具和預設相依。使用 Bedrock 或 Vertex 時還要在新環境安裝對應的[選用相依](PROVIDERS.md)，先確認你的組合另有驗證。若有同名環境變數，啟動時優先於檔案。**不要再執行初始化或覆蓋設定。**

## B　在原資料夾建立新環境

預設舊環境是 `.venv`。請先記下實際啟動路徑。如果第一行報錯或看到已有同名資料夾，停止整段操作。切勿把剩餘指令貼到既有環境。以下操作不需要管理員、啟用腳本或修改執行原則。

```powershell
if (Test-Path -LiteralPath .\.venv-0.2.0) { throw 'Target exists. Stop.' }
py -3.12 -m venv .venv-0.2.0
.\.venv-0.2.0\Scripts\python.exe -m pip install --only-binary=:all: "pip>=26.3.1"
.\.venv-0.2.0\Scripts\python.exe -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/82532fe8f84bed8ec131d56ea619717edd8c1513.zip#sha256=c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd"
.\.venv-0.2.0\Scripts\python.exe -m pip check
.\.venv-0.2.0\Scripts\python.exe -m pip show botmenagerie
```

看到 `No broken requirements found`，並確認套件位置在新環境。若顯示下載雜湊錯誤，保留檢查碼，回專案核對，勿改用浮動分支。若缺少相依，先查所選 Python 版本與套件來源，保留舊環境直到新環境可用。

<a name="identity"></a>

## C　確認實際載入的版本與檔案

```powershell
.\.venv-0.2.0\Scripts\python.exe -I -B -c "import botmenagerie as b; from pathlib import Path; from importlib.metadata import version; from hashlib import sha256; from botmenagerie import page_text as p, setup_wizard as w; print(version('botmenagerie'), b.__version__, p.__file__); print(*(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (p,w)), sep=chr(10))"
```

**第一行**應有兩個 `0.2.0` 和本機路徑，包含 `.venv-0.2.0\Lib\site-packages\botmenagerie\page_text.py`。重裝則應在 `.venv-0.2.0-b`。第二、三行須與下表相符。檔案雜湊與整個安裝 ZIP 雜湊分開比對。

| 檔案 / File | SHA-256 |
| --- | --- |
| 下載 ZIP / source ZIP | `c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd` |
| 第二行 / page_text.py | `fae6393e9369b6f059e8d6704b34f78f9ea0f66ead3db4b2603c03cf8e904347` |
| 第三行 / setup_wizard.py | `46fc5f5c5a9f7e02101255510668cc85edacc1c1020836b85ab838149f387c90` |

若要查舊版，把 C 的環境名稱改為原本的，例如 `.venv`，只查看結果。舊教學版 `3a1c680` 與合併版 `68a5b00` 都回報 `0.2.0.dev12`。前者正文雜湊以 `d278d152` 開頭，後者已與 0.2.0 相同。兩者的精靈雜湊都以 `8bdd3c97` 開頭。另見[三份來源的完整比對](release-0.2.0/README.md#sources)。

## D　檢查設定後再選擇啟動

```powershell
.\.venv-0.2.0\Scripts\botmenagerie.exe check
.\.venv-0.2.0\Scripts\python.exe -m botmenagerie.setup_wizard gui
```

看到 `Configuration OK` 後再開精靈核對角色預覽、指令群組、各伺服器與成員權限。沒有要改的設定就直接關閉。若無法開窗，改用同一行把 `gui` 改為 `tui`。不要改用其他 Python。舊設定不會因更新自動開啟網址讀取。若有變更先儲存、關閉並重新執行 `check`。它只驗本機，不保證帳號可登入或額度充足。

**只在已授權真人連線、舊程序已停、核對完帳號與費用後**才執行下一行。之後重開也用相同目錄及同一個環境名稱。

```powershell
.\.venv-0.2.0\Scripts\botmenagerie.exe run
```

先用自訂群組下的 `help`、`about`、`usage` 核對同步、網址功能狀態與用量。同步按伺服器分開進行，逐一核對。這三項不需要生成回答。不要為了驗證更新重設權杖或連續發問。

<a name="rollback"></a>

## E　安全切回

如果新版未通過檢查，勿啟動。若已啟動，先停機並確認服務已退出。保留最新設定與資料快照。回到原本的資料夾，改用**更新之前**的啟動檔。下例假設那是 `.venv`。同版重裝要切回第一份 0.2.0，請改用 `.venv-0.2.0`。

```powershell
.\.venv\Scripts\botmenagerie.exe check
```

檢查通過且有連線許可，才用該路徑把 `check` 換成 `run`。此處只切換程式。**不要把舊版 SQLite 蓋回去**，否則可能遺失新用量。若曾修改設定而無法通過，保持停機，在[本機核對備份差異](SETUP-PROMPT.md)，分別處理設定和角色檔。若資料庫不相容或損壞，保留現況，先查明原因再決定資料回復。這份測試只涵蓋表列的版本組合。

<a name="english"></a>

## English

For a fresh profile use the [English quickstart](QUICKSTART.en.md). Choose the [v0.2.0 Windows kit](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.2.0) or the pinned program source in B. Use a maintained Python 3.11+ with venv and the Windows py launcher. The Windows examples use 3.12. Tcl/Tk is needed for the GUI. Use the same Python selection throughout.

<a name="kit-en"></a>

### Windows ZIP

For an existing profile, complete step 1 below first. Download `BotMenagerie-0.2.0-Windows.zip` and `SHA256SUMS` from [v0.2.0](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.2.0). Run the [hash commands](#kit) in the download folder. Check the list itself against the release page, then the ZIP against both. Stop on any mismatch. Section C’s source ZIP digest applies only to B.

Extract into an empty `MenaKit` beside your profile folder. From the empty `MenaFirst` folder or your existing profile directory, run exactly one [installer command](#kit) instead of B. Dependencies download during installation. Only `new` initializes a profile. Use `upgrade` with an existing configuration or `reinstall` for a second copy in `.venv-0.2.0-b`. Continue at step 3 with the correct environment. For a new profile [configure and save](SETUP-PROMPT.md) before running the check.

### Pinned source and recovery

1. Stop the bot and any automatic restart. Close the editor. Keep your previous environment in place. Privately back up the entire profile while stopped, including hidden files, Prompt, backups, the complete SQLite directory with sidecars and any external paths. In the original working directory run A. Expect `True`. Never initialize an existing profile.
2. Run B one line at a time in Windows PowerShell. Stop on any error, existing target, unexpected dependency or digest mismatch. Keep the SHA-256 fragment. For a same-version reinstall, replace every `.venv-0.2.0` in B through D with `.venv-0.2.0-b`. Reinstall optional extras separately if required.
3. In C verify both versions read `0.2.0`, the loaded file is under the intended environment, and the two hashes match in order. The two earlier development builds shared one version. The newer development build already shared the 0.2.0 article parser, so also check the wizard and path.
4. In D run the local check. Verify your persona, command group and server policies in the wizard. Change `gui` to `tui` for terminal setup. Close the editor, check again after changes, and start only one authorized instance after reviewing costs. Confirm `help`, `about` and `usage` on each server under your configured group.
5. To roll back, stop the new process and check the previous executable from the same directory as in E. Switch back to it only after validation. Keep the latest database. Restoring older usage data is a separate recovery decision. If validation fails, keep both environments and inspect backups offline.
