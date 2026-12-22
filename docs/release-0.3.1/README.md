# v0.3.1 建置與驗證 / Reproduce and verify

[繁中入門](../GETTING-STARTED.zh-TW.md#install) · [English quickstart](../QUICKSTART.en.md) · [Windows ZIP](../WINDOWS-UPDATE.md#kit) · [Release notes](RELEASE.md) · [上版封存](../release-0.3.0/README.md)

### 來源 / Source

本目錄的安裝器是範本。一般安裝請使用已校驗的成品。請從 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 確認 [v0.3.1 專頁](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1)與六個附件。若該版未列出，請等待或使用[上一版與該版指南](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.0/docs/WINDOWS-UPDATE.md)。

Use the **full merge commit**, its **commit ZIP SHA-256** and **MANIFEST.sha256 SHA-256** published on that version's page. Download the linked commit ZIP as `<commit>.zip`, preserving the 40 lowercase digits. The auto-generated tag archive, a branch tip and the Windows kit have different roots or contents. No file in the source tree can pin its own final archive digest.

### 重建 / Build

以下使用空白工作目錄與 PowerShell 5.1，將固定提交 ZIP 放在該目錄。先獨立核對下載與來源。依序輸入發行頁的三個值，任何錯誤即停。每次重建都用新的目錄。使用來源中的 `build_assets.py`，不要改常數。建置只讀核對過的封存檔，另在暫存目錄工作。

Use a fresh directory on Windows x64, CPython 3.12 and PowerShell. Start with the commit ZIP alone. Follow the prompts using the version page. Stop on any nonzero exit, missing file or mismatch. Use the same build tool versions for byte comparison.

```powershell
$ErrorActionPreference = 'Stop'
$commit = (Read-Host 'Full merge commit').Trim()
$source = (Read-Host 'Commit ZIP SHA-256').Trim()
$manifest = (Read-Host 'MANIFEST.sha256 SHA-256').Trim()
if ($commit -cnotmatch '^[0-9a-f]{40}$' -or $source -cnotmatch '^[0-9a-f]{64}$' -or $manifest -cnotmatch '^[0-9a-f]{64}$') { throw 'Check input' }
$zip = "$commit.zip"
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $source) { throw 'Check source' }
if ((Test-Path .\src) -or (Test-Path .\build-env) -or (Test-Path .\out)) { throw 'Use a fresh folder' }
Expand-Archive -LiteralPath $zip -DestinationPath .\src
$tree = ".\src\BotMenagerie-$commit"
if ((Get-FileHash -Algorithm SHA256 -LiteralPath "$tree\MANIFEST.sha256").Hash -ne $manifest) { throw 'Check manifest' }
py -3.12 -m venv build-env
.\build-env\Scripts\python.exe -m pip install --only-binary=:all: pip==26.3.1
.\build-env\Scripts\python.exe -m pip install --only-binary=:all: build==1.6.1 setuptools==84.2.1 wheel==0.48.0 packaging==26.4 pyproject-hooks==1.3.3 colorama==0.4.6
.\build-env\Scripts\python.exe -m pip check
.\build-env\Scripts\python.exe -I -B -X utf8 "$tree\docs\release-0.3.1\build_assets.py" $zip .\out --commit $commit --source-sha256 $source --manifest-sha256 $manifest
Get-ChildItem -LiteralPath .\out -File | Get-FileHash -Algorithm SHA256
```

[建置器](build_assets.py)比對 ZIP 註記中的提交、根目錄、整份清單、建置器與安裝範本。它在隔離的暫存目錄執行 `python -m build --no-isolation`，核對 wheel 的 RECORD、sdist、套件資料與 MIT 授權，固定時間與封裝順序，再把實際 wheel 摘要寫入 [安裝範本](install.py)。兩個新目錄的六份檔案應逐位元組相同。若 GitHub 的壓縮檔變動，保留原校驗，先查明來源。

The kit carries the identical wheel and a generated `SOURCE.txt`. Compare the sizes and SHA-256 values of all six assets with the release page, including `SHA256SUMS` itself. The list covers the other five. [Dependency inventory](DEPENDENCIES.csv) records the reviewed default Windows versions, roles, license data and SHA-256 of each installed METADATA file. These are **metadata** hashes. Dependency downloads have their own digests. No dependency environment, credentials or user profile is bundled. See [NOTICE](NOTICE.txt) and [LICENSE](../../LICENSE).

### 離線複驗 / Offline verification

在[安裝指南](../WINDOWS-UPDATE.md)核對版本、實際位置及模組雜湊。套件與模組均須為 0.3.1。於設定目錄以安裝版的 Python 執行下列檢查，`$tree` 請設成上方已驗證之解壓目錄的**絕對路徑**。第二份環境將 `.venv-0.3.1` 換成 `.venv-0.3.1-b`。

Use the installed interpreter in each test profile. Set `$tree` to the **absolute path** of the verified extracted source root first. The installed check verifies 35 package files and replays the same 102 simulated cases. It requires isolated Python with assertions enabled and blocks outbound sockets.

```powershell
.\.venv-0.3.1\Scripts\python.exe -m pip check
.\.venv-0.3.1\Scripts\python.exe -I -B -X utf8 "$tree\docs\release-0.3.1\check_installed.py"
```

相容性測試中的 python-dotenv 1.2.1 僅限合成資料與獨立測試環境。一般安裝請採用已修正版本，本版[預設相依清單](DEPENDENCIES.csv)驗證 1.2.4。

預期 `102 / 102`，結果 SHA-256 為 `a87155b7b83b9caf88bfe25df1829be512d614b1416257fe2db51ef7008fc781`。用乾淨可編輯安裝與兩種安裝版在解壓來源根執行以下回歸。測試環境需另裝 pytest 和 pytest-asyncio。只使用合成設定。請保留故障紀錄與略過數，原生 Tk 和 NTFS 測試需要適當的 Windows 環境。

From the extracted root, use the selected test environment with pytest and pytest-asyncio. Compare an isolated editable install (python-dotenv 1.2.4) with wheel (1.2.1) and sdist (1.2.4) installations. Use 1.2.1 only for this isolated compatibility test with synthetic data. See the [upstream advisory](https://github.com/advisories/GHSA-mf9w-mj56-hr94). The reviewed default installation uses 1.2.4. Verify loaded module locations. Use synthetic fixtures only. Preserve failures and skip counts. See [#27](https://github.com/HaruLerrz/BotMenagerie/pull/27) for run-specific results and untested scope.

```powershell
python -I -B -X utf8 tests/test_operator_reference.py
python -I -B -X utf8 -m pytest -q -rs --tb=short --capture=sys -p no:cacheprovider
python -I -B -X utf8 -m pytest -q --capture=sys -p no:cacheprovider tests/test_video_routing.py -k "closed_link_before_truncated or quote_closure_ignores or bare_before_markdown or mixed_markdown_before_page_limit"
```
