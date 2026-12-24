# BotMenagerie v0.3.2 候選版重建與更新 / Candidate build and update

[發行說明 / Release notes](RELEASE.md) · [來源 / Source](#source) · [建置 / Build](#build) · [校驗 / Verify](#verify) · [安裝與更新 / Install and update](#install) · [切回 / Rollback](#rollback)

**候選版尚未正式發布。** 撰寫本指南時，[v0.3.1](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1) 仍是 Latest，日常安裝請用[該版指南](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md)。候選版使用已核對的本機附件，在獨立測試目錄以合成資料離線驗證。不要啟動 Bot 或連線。

**This candidate is unpublished.** At this stage v0.3.1 remains Latest. For normal use follow [its own guide](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md#english). Use verified local candidate files in isolated test folders with synthetic profiles. Stay offline and leave the bot stopped.

<a id="source"></a>

## 1　固定來源 / Pin the source

| 核對項目 / Input | 取得方式 / Where to look |
| --- | --- |
| 功能基準 / Feature baseline | [`e4617c5bdf0e60068f000c2442bf6e0db0160a9f`](https://github.com/HaruLerrz/BotMenagerie/commit/e4617c5bdf0e60068f000c2442bf6e0db0160a9f) · tree `8c839e74c0cd3b131b7626b774de825df95ed661` |
| 候選版 / Candidate | 從 [#41](https://github.com/HaruLerrz/BotMenagerie/pull/41) 的候選交付回報前往新 Draft，核對建置回執中的完整提交、來源 ZIP 類型和 SHA-256、根目錄 `MANIFEST.sha256` 的 SHA-256。Follow the handoff on #41 to the new candidate PR. Use the full candidate commit, source ZIP type and digest, and manifest digest from the same candidate build record. |
| 正式發布後 / After publication | 只用 [Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 對應版本頁指定的提交、封存檔及摘要。Use only the commit, archive and digests specified on the published version page. |

本候選包含 [#39](https://github.com/HaruLerrz/BotMenagerie/pull/39) 的整合、[#40](https://github.com/HaruLerrz/BotMenagerie/pull/40) 的三項修正及 [#41](https://github.com/HaruLerrz/BotMenagerie/pull/41) 的影片選段指引。先前同版號的候選缺少 #41，請勿混用封存檔、清單或校驗值。功能基準尚未包含這批發行檔。請填入**包含本目錄的固定提交**。使用 40 碼小寫 Git SHA 和兩個 64 碼小寫 SHA-256。勿使用可移動的分支名稱、標籤封存檔或 Windows 安裝包代替提交 ZIP。缺檔、指令失敗或摘要不符就停止，保留原始預期值。

Use the build that includes #39, #40 and #41. Earlier candidates with the same version lack the updated video quotation guidance in #41. Keep their archives, manifests and checksums separate. The feature baseline predates the release files. Use the **pinned commit containing this directory**, with a 40-character lowercase Git SHA and two 64-character lowercase SHA-256 values. A moving branch, tag archive or Windows kit cannot substitute for the commit ZIP. Stop on any missing file, error, nonzero exit or mismatch. Keep the original expected digests.

在 Windows x64 的新空目錄用 PowerShell 5.1 以上逐段執行。準備 Git、CPython 3.12、venv，以及同層 `Wheels` 目錄內已核對的相依 wheel。從同一份紀錄填入三個值。

Start in an empty directory on Windows x64 with PowerShell 5.1+, Git, CPython 3.12, venv and verified local dependency wheels in a sibling `Wheels` directory. Enter the three values from a single record.

```powershell
$ErrorActionPreference = 'Stop'
$commit = (Read-Host 'Pinned commit').Trim()
$source = (Read-Host 'Commit ZIP SHA-256').Trim()
$manifest = (Read-Host 'MANIFEST.sha256 SHA-256').Trim()
if ($commit -cnotmatch '^[0-9a-f]{40}$' -or $source -cnotmatch '^[0-9a-f]{64}$' -or $manifest -cnotmatch '^[0-9a-f]{64}$') { throw 'Check input' }
$zip = Join-Path (Get-Location).Path "$commit.zip"
```

**本機 Git 封存 / Local Git archive**　若紀錄指定 `git archive`，輸入已有該提交的本機儲存庫絕對路徑。Use this block only for a local Git archive. The local repository must already contain the pinned commit.

```powershell
$repo = Read-Host 'Local repository path'
if (Test-Path -LiteralPath $zip) { throw 'Use a fresh folder' }
git -C $repo -c core.autocrlf=false archive --format=zip "--prefix=BotMenagerie-$commit/" "--output=$zip" $commit
if ($LASTEXITCODE -ne 0) { throw 'Archive failed' }
```

**GitHub 提交 ZIP / GitHub commit ZIP**　若紀錄指定這種來源，略過上一段，把已取得的 `https://github.com/HaruLerrz/BotMenagerie/archive/<commit>.zip` 存為 `<commit>.zip`。同一提交的兩種封存檔位元組可能不同，各自驗證。來源 ZIP 的摘要會寫入 Windows 包的 `SOURCE.txt`。

For a GitHub commit archive, skip the local Git block. Place the specified archive at `$zip` using the full commit in the filename. Even for the same commit the two ZIPs may differ. Verify each against its own recorded hash. The Windows kit records that hash in `SOURCE.txt`.

<a id="build"></a>

## 2　雙次重建 / Build twice

先校驗 ZIP 和根清單，再使用該版 [建置器](build_assets.py)。範例使用[相依清單](DEPENDENCIES.csv)中的建置工具。清單記錄的是 METADATA 摘要，請另行核對各 wheel 的下載摘要。比對位元組時請對齊建置紀錄中的 Python、Git、壓縮函式庫及工具版本。建置器會核對 ZIP 註記、根目錄、逐檔摘要與範本，另在暫存目錄建立套件並檢查 wheel 的 RECORD 及套件內容。

Verify the ZIP and root manifest before running the builder from the extracted source. See the [dependency inventory](DEPENDENCIES.csv) for tool versions and METADATA hashes. Verify downloaded wheels separately. Match the recorded Python, Git, compression library and build tools for byte comparisons. The builder checks archive identity, file inventory, templates and package contents. Each run uses a separate temporary build tree.

```powershell
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash -ne $source) { throw 'Source mismatch' }
Expand-Archive -LiteralPath $zip -DestinationPath .\src
$tree = (Resolve-Path -LiteralPath ".\src\BotMenagerie-$commit").Path
if ((Get-FileHash -Algorithm SHA256 -LiteralPath "$tree\MANIFEST.sha256").Hash -ne $manifest) { throw 'Manifest mismatch' }
$wheels = (Resolve-Path -LiteralPath ..\Wheels).Path
if (Test-Path -LiteralPath .\build-env) { throw 'Choose a fresh build folder' }
py -3.12 -I -B -m venv build-env
if ($LASTEXITCODE -ne 0) { throw 'Missing build environment' }
$python = (Resolve-Path -LiteralPath .\build-env\Scripts\python.exe).Path
& $python -I -B -m pip --isolated --disable-pip-version-check install --no-index --find-links $wheels --only-binary=:all: pip==26.3.1
if ($LASTEXITCODE -ne 0) { throw 'Check pip wheel' }
& $python -I -B -m pip --isolated --disable-pip-version-check install --no-index --find-links $wheels --only-binary=:all: build==1.6.1 setuptools==84.2.1 wheel==0.48.0 packaging==26.4 pyproject-hooks==1.3.3 colorama==0.4.6
if ($LASTEXITCODE -ne 0) { throw 'Check build tools' }
& $python -I -B -m pip --isolated check
if ($LASTEXITCODE -ne 0) { throw 'Inconsistent build environment' }
foreach ($out in 'out-a','out-b') {
    & $python -I -B -X utf8 "$tree\docs\release-0.3.2\build_assets.py" $zip $out --commit $commit --source-sha256 $source --manifest-sha256 $manifest
    if ($LASTEXITCODE -ne 0) { throw "Build failed in $out" }
}
```

<a id="verify"></a>

## 3　六份附件 / Verify the six assets

用相同來源比對兩份完整輸出。先獨立核對 `SHA256SUMS` 本身的摘要，再依該檔核對其餘五份。把各檔大小和 SHA-256 與同一份建置紀錄逐項比對。正式版須等發行頁列出全部資料才可核對。

Compare both builds from identical inputs. Check the hash of `SHA256SUMS` itself against the trusted record before using its five entries. Compare each printed byte count and digest with that record. For an official release wait for the published inventory.

```powershell
$assets = @('BotMenagerie-0.3.2-Windows.zip','botmenagerie-0.3.2-py3-none-any.whl','botmenagerie-0.3.2.tar.gz','LICENSE','NOTICE.txt','SHA256SUMS')
$expected = (Read-Host 'Recorded SHA-256 of SHA256SUMS').Trim()
if ($expected -notmatch '^[0-9a-fA-F]{64}$' -or (Get-FileHash -Algorithm SHA256 -LiteralPath .\out-a\SHA256SUMS).Hash -ne $expected) { throw 'Unverified SHA256SUMS' }
$rows = @(Get-Content -LiteralPath .\out-a\SHA256SUMS -Encoding ASCII)
if ($rows.Count -ne 5) { throw 'Unexpected checksum list' }
foreach ($out in 'out-a','out-b') {
    if (@(Get-ChildItem -Force -LiteralPath $out).Count -ne 6) { throw "Unexpected inventory in $out" }
}
foreach ($name in $assets) {
    $a = Get-Item -LiteralPath ".\out-a\$name"
    $b = Get-Item -LiteralPath ".\out-b\$name"
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $a.FullName).Hash.ToLowerInvariant()
    if ($name -ne 'SHA256SUMS' -and $rows -cnotcontains "$hash  $name") { throw "Checksum mismatch on $name" }
    & "$env:SystemRoot\System32\fc.exe" /b $a.FullName $b.FullName | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Builds differ on $name" }
    Write-Output "$name $($a.Length) $hash"
}
```

來源 ZIP 另行保存。Windows ZIP 內應有同一份 wheel、`install.py`、`START-HERE.txt`、`SOURCE.txt`、`LICENSE` 和 `NOTICE.txt`。請核對 `SOURCE.txt` 的提交、來源 ZIP、根清單和 wheel 摘要。不要從原始碼直接執行 [安裝器範本](install.py)。成品內的安裝器已填入 wheel 摘要。

Keep the source ZIP separately. Check the six kit entries above and the commit, archive, manifest and wheel digests in `SOURCE.txt`. Run only the installer inside the verified kit. The source template lacks the final wheel digest. Python, dependencies and user data are separate from the kit.

<a id="install"></a>

## 4　安裝與更新 / Install and update

需要本機驗收時，使用上一步的 `out-a` 或同一批已驗證的本機附件。若已有附件，仍請準備同版的已驗證來源供步驟 5 使用，並依 [Windows 校驗步驟](../WINDOWS-UPDATE.md#kit) 用同一份候選紀錄的摘要核對，將解壓命令中的 `out-a` 換成已驗證的檔案目錄。以下假設同層有 `MenaKit`（尚未建立，供解壓使用）、`MenaFirst`（預先建立的空白目錄或原有合成設定目錄）及 `Wheels`（含 `pip>=26.3.1` 和所有執行相依）。三者不可互相包含。缺少本機 wheel 時請停止。**正式發布後**，一般使用者可改依 [Windows 指南](../WINDOWS-UPDATE.md) 選擇 ZIP、wheel 或 sdist，依該版專頁的校驗值驗證。

For offline checks use `out-a` or verified local files from the same build. With existing files, keep the matching verified source for step 5 and use the [Windows verification steps](../WINDOWS-UPDATE.md#kit-en) with the candidate digests and substitute the verified directory for `out-a` below. Use separate sibling folders for the kit, the empty or existing synthetic profile and trusted dependency wheels including `pip>=26.3.1`. Stop if wheels are missing. **After publication**, users can follow the [Windows guide](../WINDOWS-UPDATE.md#english) for ZIP, wheel or sdist installation using that version's published digests.

**已有資料**　先停機、停用自動重啟、關閉精靈。私下備份整個設定目錄，包含隱藏的 `.env`、`.env.private`、備份、`PROMPT_FILE` 和完整 `DATA_DIR`。另存外部路徑的資料。保留原虛擬環境及 SQLite 的 `usage.sqlite3` 與輔助檔。勿搬動或覆寫舊環境，勿在執行期間直接複製資料庫。

**Existing profiles.** Stop all instances and automatic restarts. Close the wizard. Privately back up the full profile including hidden files, backups, the persona, database directory, SQLite sidecars and external paths. Keep the old environment in place. Avoid copying a running database.

從建置目錄解壓到新目錄，再切到空白設定目錄。更新請將最後一行改成原本的工作目錄。From the build folder extract into a new directory. For updates use the original working directory in the last line.

```powershell
if (Test-Path -LiteralPath ..\MenaKit) { throw 'Keep the previous kit and choose a fresh folder' }
Expand-Archive -LiteralPath .\out-a\BotMenagerie-0.3.2-Windows.zip -DestinationPath ..\MenaKit
Get-Content -LiteralPath ..\MenaKit\SOURCE.txt -Encoding ASCII
Set-Location -LiteralPath ..\MenaFirst
```

核對來源後**只選一行**。Choose **one** command after checking the source.

| 情況 / Purpose | 離線指令 / Offline command | 環境 / Environment |
| --- | --- | --- |
| 空目錄新裝，會初始化 / New, initializes once | `py -3.12 -I -B ..\MenaKit\install.py new --wheelhouse ..\Wheels` | `.venv-0.3.2` |
| 從 v0.3.1 更新，已有 `.env` / Upgrade | `py -3.12 -I -B ..\MenaKit\install.py upgrade --wheelhouse ..\Wheels` | `.venv-0.3.2` |
| 已有 `.env`，另裝同版 / Reinstall beside the first | `py -3.12 -I -B ..\MenaKit\install.py reinstall --wheelhouse ..\Wheels` | `.venv-0.3.2-b` |

目標已存在時停止。ZIP 的 `new` 已建立 `.env` 與 `persona.txt`。只有手動安裝 wheel 或 sdist 且從未初始化的空白設定目錄，才在核對安裝後執行一次 `.\.venv-0.3.2\Scripts\botmenagerie.exe init --apply`。已有設定請勿初始化。安裝器不會啟動 Bot。

An existing target stops installation. The kit's `new` creates `.env` and `persona.txt`. Only a fresh manual wheel or sdist profile needs the one-time `init --apply` command above after package verification. Never initialize an existing profile. The installer leaves the bot stopped.

**設定相容性 / Settings.** v0.3.1 的 80 欄改為 [77 欄](../OPERATOR-REFERENCE.md)。既有 `PROSE_CLEANUP_ENABLED`、`COLLAPSE_EMOJI_JSON`、`REMOVE_EMOJI_JSON` 行可原樣保留。v0.3.2 不套用這些值，精靈也不再提供編輯或匯入。請勿補入缺少的舊欄位。保留原角色、伺服器權限及資料路徑。

The wizard now exposes 77 of the previous 80 settings. Existing lines for the three retired keys above may remain. Even if dotenv loads them, v0.3.2 ignores their values. The wizard no longer edits or imports these keys. Leave missing lines absent. Keep the persona, server permissions and data paths unchanged.

<a id="checks"></a>

## 5　離線核對 / Offline checks

從設定目錄執行。沿用步驟 2 的 `$tree` 絕對路徑，重裝時把環境名稱改為 `.venv-0.3.2-b`。檢查已安裝的 0.3.2、模組來源和 37 個套件檔案，再核對 102 個模擬取文案例。預期摘要為 `a87155b7b83b9caf88bfe25df1829be512d614b1416257fe2db51ef7008fc781`。

Run from the profile using the absolute `$tree` from step 2. For a reinstall select `.venv-0.3.2-b`. The [installed checker](check_installed.py) verifies version 0.3.2, installed locations and 37 package files, then replays 102 synthetic page reads. Expect 102/102 with the digest above.

```powershell
$installed = (Resolve-Path -LiteralPath .\.venv-0.3.2\Scripts\python.exe).Path
& $installed -I -B -m pip --isolated check
if ($LASTEXITCODE -ne 0) { throw 'Dependency mismatch' }
& $installed -I -B -X utf8 "$tree\docs\release-0.3.2\check_installed.py"
if ($LASTEXITCODE -ne 0) { throw 'Installed check failed' }
```

使用已填妥的合成設定，再執行 `.\.venv-0.3.2\Scripts\botmenagerie.exe check`。新裝的空白範本仍需設定。程序環境變數優先於 `.env`。核對 `Configuration OK`、角色與用量資料路徑。更新前後確認原設定、角色和帳本仍在。不要公開這些檔案。

With a complete synthetic profile run the `check` command above. New templates still need configuration. Process environment variables take precedence over `.env`. Verify `Configuration OK`, the persona and usage paths. Compare the profile, persona and ledger before and after the update. Keep all copies private.

### 回歸測試 / Regression tests

另備分離的測試環境，從已核對的解壓根目錄執行。對照原始碼和 wheel、sdist 安裝版。採用 python-dotenv 1.2.4，另將 1.2.1 保留給隔離的合成資料相容性測試。僅在測試環境安裝 pytest、pytest-asyncio 等測試相依。安裝版應只從各自環境的 `site-packages` 載入。先核對影片選段的 18 項語意案例，再跑定向及完整回歸。另核對無可靠引文時省略選段區塊的指引、普通 JSON 與 Python 程式碼保真、影片正文、混貼拒絕、跨入口追問、搜尋隔離及撤權。按測試名稱與基準比對，勿將重疊項目相加。

Use separate test environments for source, wheel and sdist. Use python-dotenv 1.2.4 and reserve 1.2.1 for a separate synthetic compatibility run only. Prepare pytest and pytest-asyncio offline. Run from the verified source root with the corresponding environment's Python. Use an editable install for the source check. Installed code must load from the selected environment's `site-packages`. Run the 18 video semantics cases first. Check the instruction to omit unsupported quotations and verify that ordinary JSON and Python examples survive intact. Include video layout, mixed destinations, cross-entry follow-ups, search isolation and permission revocation. Compare test names with the baseline. Counts overlap.

```powershell
python -I -B -X utf8 -m pytest -q -rs --capture=sys -p no:cacheprovider tests/test_semantic_boundary.py
python -I -B -X utf8 -m pytest -q -rs --capture=sys -p no:cacheprovider tests/test_video_selection.py tests/test_video_delivery_guard.py tests/test_q7_quote.py tests/test_q7_video.py tests/test_video_provenance.py tests/test_delivery_commit.py tests/test_external_preview.py tests/test_page_delivery_guard.py tests/test_operator_reference.py tests/test_retired_output_settings.py
python -I -B -X utf8 -m pytest -q -rs --capture=sys -p no:cacheprovider tests/test_video_delivery_guard.py tests/test_video_evidence.py tests/test_video_integrity.py tests/test_video_reply.py tests/test_video_selection.py tests/test_mixed_destinations.py tests/test_entry_search.py tests/test_delivery_commit.py tests/test_external_preview.py tests/test_access_reply.py tests/test_access_structure.py tests/test_mixed_permissions.py
python -I -B -X utf8 -m pytest -q -rs --tb=short --capture=sys -p no:cacheprovider
```

分開記錄每個環境的通過、失敗、略過和中斷。保留影片和 Tk 的偶發失敗紀錄，重跑通過仍不能確認根因。Record results, skips and interruptions per environment. Keep intermittent video and Tk failures in the record. A successful rerun alone cannot establish the cause.

<a id="rollback"></a>

## 6　切回 v0.3.1 / Return to v0.3.1

1. 先停新程序、自動重啟與精靈，另存最新設定及資料。保留最新 [SQLite 用量帳本](../USAGE-ACCOUNTING.md)，不要用更新前的副本覆蓋。回到原設定目錄，僅切換執行檔。
2. 先檢查舊版會重新讀取的三個設定。舊值可能重新生效或導致驗證失敗。使用原環境跑下列檢查。若切回第一份 v0.3.2，改用 `.venv-0.3.2`。失敗時保持停機，依[原版指南](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md) 核對路徑。

Stop the new process, automatic restarts and the editor. Save a fresh private snapshot. Keep the newest SQLite data and use the prior executable in the original folder. Review the three retired settings first. Version 0.3.1 reads them again and may reject invalid values. To return from the second v0.3.2 environment to the first use `.venv-0.3.2` instead. Stay stopped on any failure.

```powershell
.\.venv-0.3.1\Scripts\python.exe -I -B -m pip --isolated check
.\.venv-0.3.1\Scripts\botmenagerie.exe check
```

**候選驗收到此為止。** 正式發布後，僅在已核准連線且確認費用時啟用一份程式。換版或切回後，逐一檢查伺服器同步、`help`、`about` 和 `usage`，重新開啟 `ask`。欄位不符就取消。請先採用[限本人與低額度](../CONFIGURATION.md#daily)，選 `public=False`、`web=off`。省略 `public` 時出廠預設公開。私人顯示仍可能送出資料給供應商。

**Candidate verification ends here.** After publication and authorisation, review costs and run only one instance. On each switch check sync, `help`, `about` and `usage` per server. Reopen `ask` and cancel if the options differ. Start owner-only with low limits, `public=False` and `web=off`. The factory default is public. Private replies may still send input to providers.
