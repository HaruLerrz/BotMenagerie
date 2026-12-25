# Windows 安裝、並存更新與切回

[English instructions](#english) · [首次設定](GETTING-STARTED.zh-TW.md#install) · [換版後同步](#sync) · [驗證 ZIP](#kit) · [手動安裝](#manual) · [檢查檔案](#identity) · [切回](#rollback)

在 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 確認 **v0.3.2** 已正式發布後，才使用該版附件及校驗值。若查無此版或仍標示為預發行，請使用當前穩定版及其同版指南。候選複驗以[固定提交重建](release-0.3.2/README.md)或取用經核對的本機附件，使用回執中相同提交的檔名、大小與 SHA-256。只用合成資料及離線套件，不啟動 Bot。

<a id="sync"></a>

## 換版與切回都要逐伺服器確認

**v0.3.2 的 `ask` 只認 `public`。** 私人選 `public=False`，公開選 `public=True`，省略依 `PUBLIC_DEFAULT`，出廠公開。舊 `private=True` 只供 v0.2.0 辨識。私人回覆只限制 Discord 顯示，外部供應商仍可能收到內容。直接提及及訊息回覆會公開。

1. 先完成下方安裝和本機檢查。只在獲准連線且已確認費用時啟動一份程式。每次換版或切回都要重新同步。第一個伺服器同步失敗會中止啟動，其餘可能單獨失敗。
2. 逐一確認伺服器、Bot、`COMMAND_GROUP`、`help` 及 `about`。關閉舊表單，重開 `ask` 核對選項，無須送出問題。欄位不符就取消，先查該伺服器同步和執行檔位置。程式不轉換舊選項。
3. 首試限本人、私人頻道、個人與全服務各 3 次，選 `public=False`、`web=off`，關閉進階功能。見[出廠、首次試跑、日常自選](CONFIGURATION.md#daily)。

<a id="protect"></a>

## A　先保護資料

**從 v0.3.1 更新**　保留 `.venv-0.3.1`，下載與解壓請用新目錄。從原設定目錄選 `upgrade`，建立 `.venv-0.3.2`。請保留三項已停用的[回覆整理設定](release-0.3.2/README.md#install)原值，切回前先檢查。舊版若誤存僅含 BOM 和空白的角色檔，請先依[角色復原說明](SETUP-PROMPT.md#bom-recovery)確認有同一目標的有效備份。`check` 未通過時請保持停機。

**新裝**請先備好 Python 和資料夾，直接到 B。**更新或重裝**請先完成以下三步。

1. 停止現有服務與精靈。若在 PowerShell 執行，按 Ctrl+C，等提示字回來。若曾設自動重啟，先確認已停下來。同一個 Bot 只能執行一份。這些指令不會替你停機。
2. 以私人方式備份整份設定資料夾，包括隱藏的 `.env`、`.env.private`、其他備份、`PROMPT_FILE` 指定的檔案及完整 `DATA_DIR`。預設為 `persona.txt`、`data`。SQLite 的 `usage.sqlite3` 及可能存在的同名輔助檔都要保留。自訂到別處的資料也要另存。舊虛擬環境請保留在原位，勿搬移、覆寫或上傳。
3. 回到**舊程式原來的工作目錄**開 PowerShell。舊教學預設是 `$HOME\MenaFirst`。檢查下列結果，見到 `True` 才繼續。請確認角色與資料路徑正確，不要把檔案清單貼到公開地方。

```powershell
Test-Path -LiteralPath .\.env -PathType Leaf
Get-ChildItem -Force -Name
py -3.12 --version
```

範例使用 Python 3.12。需要另有可取得安全更新的 Python 3.11 以上、py 啟動器和 venv，視窗還需要 Tcl/Tk。選用其他版本時請一併替換 `3.12`。安裝會向可信的套件來源取得安裝工具、建置工具和預設相依。使用 Bedrock 或 Vertex 時還要在新環境安裝對應的[選用相依](PROVIDERS.md)，先確認你的組合另有驗證。若有同名環境變數，啟動時優先於檔案。**不要再執行初始化或覆蓋設定。**

<a name="kit"></a>

## B　下載與校驗 / Verify the download

準備有安全更新的 Python 3.11 以上、`py`、venv 及 Tcl/Tk。以下在 Windows PowerShell 5.1 用 3.12 示範。預設安裝會從套件索引下載相依。逐行操作，出錯或退出碼非 0 就停。

1. 在私有、不同步的位置準備同層目錄。`MenaFiles` 放下載檔，`MenaKit` 留待解壓，`MenaFirst` 是空白的新設定目錄或你原有的工作目錄。**設定目錄與安裝包不可互相包含**。已有同名目錄請先確認內容，不覆寫。
2. 從 v0.3.2 正式發行頁將 `BotMenagerie-0.3.2-Windows.zip` 與 `SHA256SUMS` 下載到 `MenaFiles`。離線複驗則將同一候選建置的兩個檔案放到該目錄。GitHub 自動提供的 Source code 另有用途。先依發行頁或同一候選提交的回執核對大小，從 `MenaFiles` 開啟 PowerShell，執行下段。提示時輸入該版回執或發行頁上 **`SHA256SUMS` 自己的 64 碼 SHA-256**。手動安裝者把 `$asset` 改為[下方檔名](#manual)。

```powershell
$ErrorActionPreference = 'Stop'
$expected = (Read-Host 'SHA256SUMS SHA-256 for the exact v0.3.2 build').Trim()
if ($expected -notmatch '^[a-fA-F0-9]{64}$' -or (Get-FileHash -Algorithm SHA256 -LiteralPath .\SHA256SUMS).Hash -ne $expected) { throw 'Invalid SHA256SUMS' }
$asset = 'BotMenagerie-0.3.2-Windows.zip'
$pattern = '^([a-f0-9]{64})  ' + [regex]::Escape($asset) + '$'
$rows = @(Get-Content -LiteralPath .\SHA256SUMS -Encoding ASCII | Where-Object { $_ -cmatch $pattern })
if ($rows.Count -ne 1 -or (Get-FileHash -Algorithm SHA256 -LiteralPath $asset).Hash -ne $rows[0].Substring(0,64)) { throw 'Invalid download' }
Write-Output 'Verified'
```

看到 `Verified` 才繼續。若校驗失敗，不執行下載內容，不自行改掉預期值。選 ZIP 的人在同一個視窗解壓。選 wheel 或 sdist 的人跳到[手動安裝](#manual)。

```powershell
if (Test-Path -LiteralPath ..\MenaKit) { throw 'Keep existing kit. Choose another folder.' }
Expand-Archive -LiteralPath .\BotMenagerie-0.3.2-Windows.zip -DestinationPath ..\MenaKit
```

進入**設定目錄**（例如 `Set-Location -LiteralPath ..\MenaFirst`）。只執行下表的一行。安裝器會再次核對內附的 wheel、安裝位置、套件與模組版號。`SOURCE.txt` 另列固定提交、該提交 ZIP、根清單和 wheel 的校驗值。

| 情況 / Purpose | 指令 / Command | 目標 / Target |
| --- | --- | --- |
| 新裝，空白目錄，自動初始化一次 / New | `py -3.12 -I -B ..\MenaKit\install.py new` | `.venv-0.3.2` |
| 已有 `.env`，保留資料 / Upgrade | `py -3.12 -I -B ..\MenaKit\install.py upgrade` | `.venv-0.3.2` |
| 同版另裝，保留第一份 / Reinstall | `py -3.12 -I -B ..\MenaKit\install.py reinstall` | `.venv-0.3.2-b` |

省略模式等於 `new`，只能在空目錄執行。可在指令末尾加 `--wheelhouse ..\Wheels`，只用備妥的可信 wheel（含適用的 `pip>=26.3.1` 和全部執行相依）。目標已存在會停止。若中途失敗，保留原環境與資料，先查失敗原因。已有設定時安裝器最後會跑 `check`。成功後到 C。重裝請將 C、D 各指令的 `.venv-0.3.2` 換成 `.venv-0.3.2-b`。

<a id="manual"></a>

### B 的替代方式 / Manual wheel or sdist

從同版專頁取得 `botmenagerie-0.3.2-py3-none-any.whl` 或 `botmenagerie-0.3.2.tar.gz` 和 `SHA256SUMS`。依 B 校驗該檔，免解壓。從設定目錄逐行執行。使用 sdist 時，把第 4 行的檔名換成 `botmenagerie-0.3.2.tar.gz`，pip 會另取建置相依。若同版另裝，先將此處和 C、D 的環境名稱全部改成 `.venv-0.3.2-b`。

```powershell
if (Test-Path -LiteralPath .\.venv-0.3.2) { throw 'Target exists. Stop.' }
py -3.12 -m venv .venv-0.3.2
.\.venv-0.3.2\Scripts\python.exe -m pip install --only-binary=:all: "pip>=26.3.1"
.\.venv-0.3.2\Scripts\python.exe -m pip install ..\MenaFiles\botmenagerie-0.3.2-py3-none-any.whl
.\.venv-0.3.2\Scripts\python.exe -m pip check
.\.venv-0.3.2\Scripts\python.exe -m pip show botmenagerie
```

<a name="identity"></a>

## C　核對程式 / Check the installed package

```powershell
.\.venv-0.3.2\Scripts\python.exe -m pip check
.\.venv-0.3.2\Scripts\python.exe -I -B -c "import botmenagerie as b; from pathlib import Path; from importlib.metadata import version; from hashlib import sha256; from botmenagerie import page_text as p, setup_wizard as w; print(version('botmenagerie'), b.__version__, p.__file__); print(*(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (p,w)), sep=chr(10))"
```

應看到 `No broken requirements found`、兩個 `0.3.2` 和選定環境下的 `Lib\site-packages\botmenagerie\page_text.py`。最後兩行依序與下表比對。版號與這兩個檔案不足以識別同版號的不同建置。請按 v0.3.2 正式發行頁核對 `SHA256SUMS` 自身摘要及所選 ZIP、wheel 或 sdist 的摘要。使用 Windows ZIP 時，另核對包內的 `SOURCE.txt`。離線複驗候選時，改用 [#42](https://github.com/HaruLerrz/BotMenagerie/pull/42) 中符合完整提交的回執。再用[同一提交的檢查程式](release-0.3.2/README.md#checks)核對 37 個檔案。

The version and these two files alone cannot distinguish builds with the same version number. Check the digest of `SHA256SUMS` and of the selected ZIP, wheel or sdist against the v0.3.2 release record. Only the Windows ZIP includes `SOURCE.txt`. If using that kit, verify it too. For offline candidate checks, use the record for the exact commit in [#42](https://github.com/HaruLerrz/BotMenagerie/pull/42). Then run the [matching installed check](release-0.3.2/README.md#checks) for all 37 files.

| 檔案 / File | SHA-256 |
| --- | --- |
| `page_text.py` | `5cefcb642e251c79a7ece81b5875a085662171f35935538ba3006dfd88030299` |
| `setup_wizard.py` | `f4ddbf7abca11a98c3cff7e04a328734b0cbeb11b32fb6f51962f132402669e2` |

**僅限手動安裝 wheel 或 sdist 且從未初始化的新目錄**，確認除虛擬環境外沒有資料，執行一次 `.\.venv-0.3.2\Scripts\botmenagerie.exe init --apply`。ZIP 新裝已完成初始化。已有資料一律不執行 `init`。

<a id="check"></a>

## D　設定與檢查 / Verify settings

從設定目錄開啟[精靈](SETUP-PROMPT.md)。新裝請先完成[首次設定](GETTING-STARTED.zh-TW.md#wizard)。更新者核對角色、權限、用量路徑和啟動環境，沒有要改的值就取消。需要終端選單時把 `gui` 換成 `tui`。關閉編輯器後再檢查。

```powershell
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard gui
.\.venv-0.3.2\Scripts\botmenagerie.exe check
```

`Configuration OK` 僅代表本機檢查通過。只有獲准連線且確認帳號和預算後，才另行執行 `.\.venv-0.3.2\Scripts\botmenagerie.exe run`。依[同步步驟](#sync)逐個確認。用 `usage` 檢查本機計數，無須向模型發問。

<a name="rollback"></a>

## E　切回 / Roll back

停掉新程序與自動重啟，保留最新設定和資料快照。留在原設定目錄。從 `.venv-0.3.2-b` 切回第一份 0.3.2 時，執行下面兩行。若原環境另有名稱，改用原本執行檔，並按其版本指南核對。

```powershell
.\.venv-0.3.2\Scripts\python.exe -m pip check
.\.venv-0.3.2\Scripts\botmenagerie.exe check
```

若要從 0.3.2 切回保留的 **0.3.1**，改在同一個資料目錄執行下列兩行。不要重新初始化。

To roll back to the preserved **0.3.1**, stop the new process and automatic restarts, keep the latest data and use this pair instead, from the same profile directory. Do not run `init` again.

```powershell
.\.venv-0.3.1\Scripts\python.exe -m pip check
.\.venv-0.3.1\Scripts\botmenagerie.exe check
```

確認角色與 `DATA_DIR` 未改。切回只改用哪個執行檔，**保留最新帳本**，不要覆蓋 SQLite。檢查失敗時保持停機，私下核對[備份差異](SETUP-PROMPT.md)。通過且獲准後才把選定路徑的 `check` 換成 `run`，再[核對每個伺服器](#sync)。要回到 0.3.1，請改用原有 `.venv-0.3.1` 和[該版校驗值](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md#identity)。切回後將失去本次修正，舊版可能再次套用已停用的回覆整理設定。

<a name="english"></a>

## English

**v0.3.2 accepts only `public` for `ask` visibility.** Choose `public=False` for private Discord display or `public=True` for the channel. Omission follows `PUBLIC_DEFAULT` (factory public). Providers may still receive private input. `private=True` identifies v0.2.0 only. After a switch in either direction, check command sync in every guild when authorized to connect. First-server failure stops startup. Later guilds may fail individually. Reopen the form and cancel on any mismatch. No prompt is needed. Use the [owner-only trial settings](QUICKSTART.en.md#3-configure-the-wizard) before the first question.

<a name="kit-en"></a>

### Windows ZIP

1. Use a maintained Python 3.11+ with Tk and venv. The examples use Windows PowerShell 5.1 and `py -3.12`. Follow the [first setup guide](QUICKSTART.en.md#2-install-in-an-empty-folder) for a new profile. For an existing one, [stop and back up first](#protect). Stop automatic restarts and close the wizard. Keep the old environment in place. Privately back up the whole profile, including hidden files, backups, persona, the SQLite directory with sidecars and any external paths. Run A from the original working directory and expect `True`. Never reinitialize it.
2. Use the v0.3.2 files and checksums only if [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) lists **v0.3.2** as a full release. If it is missing or marked as a pre-release, use the current stable release and its matching guide. For [offline verification](release-0.3.2/README.md), use synthetic data, matching local files, the exact commit’s review digests and `--wheelhouse`. Keep the bot stopped. For a full release, obtain `BotMenagerie-0.3.2-Windows.zip` and `SHA256SUMS` from its version page. Place both files in `MenaFiles`. Check sizes and run the [verification block](#kit) with the hash of **SHA256SUMS itself**. Stop on any mismatch or nonzero exit. After `Verified` extract into a new sibling `MenaKit`.
3. Change to the empty `MenaFirst` or original profile directory. Use exactly one command in the B table. `new` (also the default) initializes once, `upgrade` requires `.env`, `reinstall` creates `.venv-0.3.2-b` beside the first environment. Existing targets are refused. Default installation downloads dependencies. Append `--wheelhouse ..\Wheels` for a trusted complete local set including pip. For a reinstall use the `-b` environment in C and D.
4. **Manual alternative** — download the wheel or sdist named in [manual installation](#manual) instead. Use that exact filename as `$asset` in B, verify as above, skip extraction and run the manual block from your profile. Substitute the tarball filename on line 4 for sdist. It needs build dependencies too.
5. In [C](#identity) check `pip check`, both `0.3.2` versions, the selected site-packages path and both hashes in order. Only a **fresh manual** profile needs `.\.venv-0.3.2\Scripts\botmenagerie.exe init --apply` once. In [D](#check) save the initial settings or inspect the existing ones, close the wizard and run `check`. Use the same Python for `gui` and `tui`. Check the account and costs separately before an authorized start. Confirm `help`, `about` and `usage` in each server.
6. To [switch back](#rollback), stop the new process, keep the newest data, and validate the original environment in the same working directory. E shows both the switch from `-b` to the primary 0.3.2 environment and a return to 0.3.1. Check the original executable and recheck sync after an authorized restart. Keep both environments if validation fails. Do not overwrite SQLite or initialize again. To return to 0.3.1, use the preserved `.venv-0.3.1` and [its own checks](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md#identity). The old version may apply previously saved cleanup options again.
