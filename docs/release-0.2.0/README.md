# BotMenagerie 0.2.0 · Windows 候選驗收

2026-12-20 · [#10 工單 R2](https://github.com/HaruLerrz/BotMenagerie/issues/10#issuecomment-7880457040) · **僅供獨立複驗，未發行**。程式版號 `0.2.0` 代表此候選的封裝內容。既有 `0.2.0.dev12` 安裝不會自行切換。下列數量有重疊，請勿相加。

[首次安裝](../GETTING-STARTED.zh-TW.md#install) · [English quickstart](../QUICKSTART.en.md) · [更新與切回](../WINDOWS-UPDATE.md) · [開啟精靈](../SETUP-PROMPT.md) · [中英文 Release 草案及發行計畫](RELEASE.md)

<a name="sources"></a>

## 固定來源與版本辨識

| 公開程式提交 | 套件及模組版號 | 原始碼 ZIP SHA-256 |
| --- | --- | --- |
| [舊教學 `3a1c680d6db627a2a52bd946f7fb18439763fc05`](https://github.com/HaruLerrz/BotMenagerie/archive/3a1c680d6db627a2a52bd946f7fb18439763fc05.zip) | 0.2.0.dev12 | `41a4b5fa6fffe514307bce639160cf0929b71617ff496e3d015261d1dd64e56d` |
| [合併 #21 的 main `68a5b009ba60f98fb7eb4ebe0678e142bbaee77e`](https://github.com/HaruLerrz/BotMenagerie/archive/68a5b009ba60f98fb7eb4ebe0678e142bbaee77e.zip) | 0.2.0.dev12 | `2ec2773a25a9bd399c878924440b7571c4dde74445b4cc66d9b028dcd8bd169b` |
| [候選 `82532fe8f84bed8ec131d56ea619717edd8c1513`](https://github.com/HaruLerrz/BotMenagerie/archive/82532fe8f84bed8ec131d56ea619717edd8c1513.zip) | 0.2.0 | `c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd` |

- [#21](https://github.com/HaruLerrz/BotMenagerie/pull/21) 送驗 head `87c2fa0c3d76409323490279bbf88ad4e8872f3e` 與合併基準共用 tree `730729b8399d30d54ca50cd09a8e4b281c8961e7`，差異 0 檔。兩個開發版 ZIP 均檢查來源，舊教學沿用已下載的公開封存檔，並與本輪匿名重下載檔逐位元組比對。候選另用 PowerShell 5.1 的下載指令匿名複驗，兩份 ZIP 相同。舊版已有 `read_links` 選項，不能用它判斷是否包含新版取文。
- 這份候選的程式 tree 為 `f0a9c1ba7435e60e48ef8ca145571903fa13c1fd`。匿名下載 ZIP 共 878,926 bytes。比對 140 個 Git blob，清單覆蓋另外 139 檔，`MANIFEST.sha256` 的 SHA-256 為 `b1c309467c57dab159c311d73c09bbdec5795c4635273ab29c2160862eb45bbe`。後續送驗文件、重建工具與根清單另作提交，不以文件提交或 GitHub 自動產物取代下表來源。
- 兩個舊版的 `setup_wizard.py` 都是 `8bdd3c9784930aebe1f807ceb6ae5c59270c1122f0d13e2e9e7930d11ecb3771`。舊教學的 `page_text.py` 是 `d278d1525cfa5c5a8c7440ed94ca1ba6640261b7a4144d49ad633c275f03a2ad`。合併版的正文已與候選相同。
- 候選 `page_text.py` 為 `fae6393e9369b6f059e8d6704b34f78f9ea0f66ead3db4b2603c03cf8e904347`，`setup_wizard.py` 為 `46fc5f5c5a9f7e02101255510668cc85edacc1c1020836b85ab838149f387c90`。每個安裝環境都檢查實際載入目錄、`importlib.metadata.version("botmenagerie")`、`__version__`、預期的 32 個程式和資源檔、入口與已安裝 RECORD。完整路徑只留在測試環境。

## 六項本機候選資產

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `BotMenagerie-0.2.0-Windows.zip` | 155,116 | `e97b7f0e221a47d9146f15465d14d66adaf6716a0663c09f9d543aea50ae18f6` |
| `LICENSE` | 1,082 | `cea95406cd48a94045af1ce5deec9d7534870dcf209d930960e0e664c149bd7f` |
| `NOTICE.txt` | 698 | `6549a781d46904c1bcaa9f26e7fdcbbd106eb5c88e7b3de87725566ce140a697` |
| `SHA256SUMS` | 442 | `7ec0bad736fae6e210ccf53d15db596f7103ee8df85c4e43e46f88bcfde0f318` |
| `botmenagerie-0.2.0-py3-none-any.whl` | 151,913 | `53bfaef9364bc0fbf629688b38bf6869b679e008b861fcf0a97bfc3140cf2a9d` |
| `botmenagerie-0.2.0.tar.gz` | 229,368 | `5b7bc243fbaf999c0e826a0cbb5e48a6d24a4ca9fe062f37f71af25c2758ba3e` |

`SHA256SUMS` 列其餘五檔。表中另列校驗檔自身雜湊。Windows ZIP 是一般使用者的**預定**入口，內含 wheel、`install.py`、`START-HERE.txt`、`SOURCE.txt`、LICENSE、NOTICE.txt。ZIP 不含 Python、第三方套件環境或獨立執行檔。未上傳任何候選二進位。**目前請依教學使用已核實的公開原始碼 ZIP。**

### Reproduce the build / 監工重建

Use a clean checkout of this PR for the review scripts. Keep the downloaded program ZIP unchanged. The build verifies the archive and manifest before reading the program. The commands below are for a new build folder in the checkout root. Use an approved index or verified local equivalents. Stop if a target already exists. Run one line at a time in Windows PowerShell 5.1.

```powershell
if ((Test-Path .review-build) -or (Test-Path .review-files) -or (Test-Path program.zip)) { throw 'Choose a clean directory' }
Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/HaruLerrz/BotMenagerie/archive/82532fe8f84bed8ec131d56ea619717edd8c1513.zip' -OutFile program.zip
if ((Get-FileHash -LiteralPath program.zip -Algorithm SHA256).Hash -ne 'c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd') { throw 'Source mismatch' }
py -3.12 -m venv .review-build
.\.review-build\Scripts\python.exe -m pip install --only-binary=:all: "pip==26.3.1"
.\.review-build\Scripts\python.exe -m pip install "build==1.6.1" "setuptools==84.2.1" "wheel==0.48.0" "packaging==26.4" "pyproject-hooks==1.3.3" "colorama==0.4.6"
.\.review-build\Scripts\python.exe -m pip check
.\.review-build\Scripts\python.exe -I -B -X utf8 .\docs\release-0.2.0\build_assets.py .\program.zip .\.review-files
Get-ChildItem -LiteralPath .\.review-files -File | Get-FileHash -Algorithm SHA256
```

[建置腳本](build_assets.py) 在新的暫存目錄用 `python -I -B -X utf8 -m build --no-isolation` 建置，在保留內部檔案內容與 wheel RECORD 的前提下固定容器順序、時間戳記、擁有者與權限。[安裝入口範本](install.py) 的 wheel 雜湊由建置時填入，不能單獨拿範本安裝。使用相同輸入、Windows x64 及 CPython 3.12.10，分別用既有建置工具與全新建置環境跑兩次，建置均退出 0，**六檔逐位元組相同**。其他 Python、壓縮器或工具版本須重新比對。建置輸出留在本機，勿提交 Git。

### 安裝後複驗

從[更新指南](../WINDOWS-UPDATE.md#identity)核對程式路徑與雜湊。若已取得本 PR 的[離線複驗腳本](check_installed.py)，在獨立測試資料夾把它另存為 `check_installed.py`，使用剛安裝的環境執行。腳本不使用憑證、Discord、真實網頁或模型，保留 Windows asyncio 本機通訊。勿在含未信任程式碼的資料夾啟動 Bot。

```powershell
.\.venv-0.2.0\Scripts\python.exe -m pip check
.\.venv-0.2.0\Scripts\python.exe -I -B .\check_installed.py
```

預期 `102 / 102 failed []`，輸出資料 SHA-256 為 `a87155b7b83b9caf88bfe25df1829be512d614b1416257fe2db51ef7008fc781`。驗 96 組連號、排序及容器案例，另驗兩種單篇、無歸屬與資訊流、同篇含更正及分篇共 6 組。這是本次公開重現集，不包括監工保留的盲測。

## 測試方法與結果

Windows 11 AMD64、Windows PowerShell 5.1.26100.10248、CPython 3.12.10、discord.py 2.7.1、pytest 9.2.0、pytest-asyncio 1.5.0。全部使用合成設定。Windows 桌面測試建立獨立桌面，檢查 `UOI_IO=0` 才載入 Tk。未操作使用者前景桌面。

**安裝相依**　固定程式 ZIP 以匿名 HTTPS 另行下載並驗證，再用本地檔案 URI 保留相同的 `#sha256=`。安裝使用 `--no-index --find-links`，Windows 入口用 `--wheelhouse`。依本專案前次安裝的 SHA-256 清單重新核對 1,427 個檔案，從檢查過的安裝內容及 RECORD 組成只供本機離線解析的 22 個執行和 6 個建置測試 wheel。pip 26.3.1 使用已核對的獨立 wheel。這些測試輸入不隨包交付。實際執行 pip 的相依解析及 ZIP、sdist 的隔離建置，未驗網路套件索引或新帳戶安裝畫面。

| 驗收路徑 | 執行內容及可觀察結果 | 退出碼 |
| --- | --- | --- |
| 四條全新安裝 | Windows ZIP 的 `install.py new`、固定 ZIP、wheel、sdist 各自全新 venv。版本皆 0.2.0，`pip check`、`pip show botmenagerie`、32 檔比對、`init --apply`、`list` 80 欄通過。空白設定缺憑證時拒絕啟動檢查。 | 安裝等均 0，未填憑證的 `check` 預期 2 |
| 首次使用 | Windows ZIP（含空格及中文目錄）與固定 ZIP 都由 GUI 建立可用的合成設定。設定只允許本人、私人、網址關閉。模擬 `ask` 各一次並重開，保留用量 1，重開新增請求 0。 | 0 |
| 舊教學 → 0.2.0 | 用教學版建立舊環境後，執行 Windows 包的 `upgrade`、`reinstall`，新環境分開安裝。不重跑初始化。切回第一份候選，再切回原開發版。原 venv 全檔雜湊不變。 | 各 0 |
| 含 #21 的 main → 0.2.0 | 在既有資料夾從固定 ZIP 安裝兩個獨立環境，分別完成升級、同版重裝、重開、兩次切回。切回舊版再次按原安裝紀錄核對。 | 各 0，驗收工具中斷見下文 |
| 兩條升級共同驗證 | 每版使用原資料位置。核對設定及角色位元組、備份、角色預覽、自訂群組與三個伺服器的擁有者、限定角色、一般成員政策。核對 SQLite 完整性、每日次數、呼叫明細、彙總與提問表。升級前 1，升級後 1，模擬回答後 2，重裝後 2，再回答後 3，兩次切回仍為 3。 | 各 0 |
| 已安裝的正文與版本 | 四份全新安裝加兩條更新、兩條重裝，8 個環境均通過載入路徑、雜湊與 102 項檢查。 | 各 0 |
| 負例 | 損壞 wheel、已有資料卻選新裝、已存在目標目錄都被拒絕。錯誤 ZIP 雜湊、缺執行相依、無效 owner 啟動檢查均停止。舊版檔案、資料、`check` 及離線重開正常。 | 前三項各 2，後三項各 1，其中 `check` 本身為 2，舊版複查 0 |

### 命令與介面

新裝、更新、重裝的逐行指令分別在[新裝](../GETTING-STARTED.zh-TW.md#install)、[更新 B 到 E](../WINDOWS-UPDATE.md)與[Windows 入口](START-HERE.txt)。離線命令中，`python`、`botmenagerie` 分別代表該環境下的 `Scripts\python.exe`、`Scripts\botmenagerie.exe`，沒有啟用全域環境。`$deps`、`$uri` 為本機驗證過的測試相依路徑與對應檔案 URI，`$hash` 為該檔 SHA-256。以下是各分支命令摘要，並非連續安裝指令。

```text
py -3.12 -m venv .venv
py -3.12 -m venv .venv-0.2.0
py -3.12 -m venv .venv-0.2.0-b
python -m pip install --no-index --find-links $deps --only-binary=:all: "pip>=26.3.1"
python -m pip install --no-index --find-links $deps "$uri#sha256=$hash"
python -m pip check
python -m pip show botmenagerie
py -3.12 -I -B ..\MenaKit\install.py new --wheelhouse $deps
py -3.12 -I -B ..\MenaKit\install.py upgrade --wheelhouse $deps
py -3.12 -I -B ..\MenaKit\install.py reinstall --wheelhouse $deps
botmenagerie init --apply
python -m botmenagerie.setup_wizard gui
python -m botmenagerie.setup_wizard tui
python -m botmenagerie.setup_wizard list
python -m botmenagerie.setup_wizard check
botmenagerie check
```

- **GUI**　實際安裝模組在隔離桌面執行。繁中「BotMenagerie｜機器人設定」與 English「BotMenagerie | Bot settings」、8 頁、80 欄、2 項金鑰遮罩、語言切換及重開、關閉取消、設定驗證、伺服器編輯器 6 欄與暫存、儲存、角色預覽均通過。560×480 驗過捲動、底列、`.env` 及 Prompt 各自「檢視差異」前禁用回復、之後「繼續回復」可見、二次確認、逐位元組還原與新備份。各程序退出 0。
- **終端**　使用合成選單輸入和隱藏輸入替身，實際 TUI 英文選單兩路各完成兩次驗證、儲存與伺服器設定，包含切換服務商、保留空白秘密輸入及 Prompt 備份。未驗實體鍵盤回顯。CLI 驗 `config-export` 的兩項遮罩、`guild-list`、`set --stdin-value`、`prompt-edit`、`config-backups`、`prompt-backups`、兩種 `backup-preview`、兩種 `restore` 預演及實際寫入。各退出 0，設定與角色逐位元組還原。
- **失敗提示**　封裝只註冊 `botmenagerie`。模擬匯入失敗、初始化 RuntimeError、OSError，原提示指向不存在的命令。修正後三項均退出 2，提示 `python -m botmenagerie.setup_wizard tui`，無原始例外內容、無寫入。已在安裝版驗證可用的 TUI。
- **Discord**　使用安裝版 SDK、實際 CommandTree 序列化與合成傳輸。自訂群組在三個伺服器各含 6 個命令。第一個同步失敗傳出 HTTP 403，中止後續同步。第二個失敗只記 `Additional guild command sync failed; status=403`，再同步第三個。沒有輸出伺服器 ID 或原始錯誤。另驗未授權帳號、其他伺服器、錯誤頻道、私訊、身分組與可見性。啟動測試在載入實際 console 入口前替換 Gateway 和 HTTP 傳輸、封鎖外連，模擬中斷與關閉。沒有啟動現役服務。
- **13/13，退出 0**　同步失敗兩例、三個條件全排列 8 例、拆篇、空頁及無檢視權限。即使關閉網址，`ask` 仍有預設 false 的 `read_links`。以 `about` 查「明示讀取網址」。僅 `EXTRA_ENABLED`、`URL_READ_ENABLED` 及文字能力同時成立才讀，另需通過權限。以合成 HTML 和 httpx 模擬傳輸核對明示取文，同篇一頁產生 1 次模擬回答，供應商收到的文字含文末更正。不同篇及空頁各讀一頁、零生成。撤銷檢視權限時零讀取、零生成。自動選取另有供應商工具能力要求。未改授權或產品預設。

### 完整套件及未通過紀錄

下列為等效 pytest 參數。實跑傳入 `pytest.main`，從逐檔驗過的來源複本匯入，禁用外掛自動載入，使用非前景桌面及程序內網路限制。只在這些保護下跑 UI 測試。

```text
python -B -m pytest -q -p no:cacheprovider -p pytest_asyncio.plugin -o asyncio_default_fixture_loop_scope=function --tb=short tests/test_setup_wizard.py
python -m pytest -p no:cacheprovider -p pytest_asyncio.plugin -o asyncio_default_fixture_loop_scope=function --asyncio-mode=auto -ra --tb=short -q --durations=4 tests/test_setup_wizard.py tests/test_setup_ui_real.py tests/test_setup_i18n.py tests/test_bootstrap.py tests/test_link_setup.py
python -m pytest -p no:cacheprovider -p pytest_asyncio.plugin -o asyncio_default_fixture_loop_scope=function --asyncio-mode=auto -ra --tb=short -q --durations=4 tests
```

| 輪次 | 真實結果 | 退出碼 |
| --- | --- | --- |
| 加入三個失敗案例後，修正前 | 沙箱 3 通過、6 失敗，含 3 項額外檔案權限干擾。用正常隔離檔案權限 6 通過、3 失敗，確認原錯誤提示。 | 1、1 |
| 修正提示後，版號調整前 | 9 通過，另有 28 項定向通過。 | 0、0 |
| 固定 0.2.0 定向 | 27 通過、1 項 Tk 略過。略過的對話框測試單獨 1 通過。 | 0、0 |
| 完整 A | 1,110 通過、63 子測試通過、1 失敗，原生視窗建立時出錯。 | 1 |
| 診斷 | 19 項備份及 GUI 測試、32 次建立 Tk 視窗均通過。 | 0、0 |
| 完整 B | 1,110 通過、63 子測試通過、1 略過。Tk 載入佈景時報讀不到 `ttk/defaults.tcl`。 | 0 |
| 完整 C | **1,111 通過、63 子測試通過、0 失敗、0 略過**。56.93 秒，對外連線嘗試 0。 | 0 |

完整 C 只在子程序指定同一台機器逐檔核對的 Tcl/Tk 資源副本（832 + 175 檔）。三輪套件用同一份候選與斷言。原本的間歇性 Tk 資源讀取問題尚未證明根因，不能把原生使用者桌面列為全程無故障。原始完整日誌留在本機，A、B、C 的 SHA-256 依序為

```text
42466e242026cdef8f31624e18a8650937944ae2e6117334e1e3ea8426cb220a
77789a8bed1bf2895efd5b49bb5c5da90cfc381f9a75533310c4cee382d9194b
1a9a39b6ed7d0532e43fe646f2ce1338efb628e39a85ed746e07cc618766872f
```

另保留四次應用驗收工具中斷（各退出 1）。離線防護起初擋住 asyncio 自用的 loopback，日誌擷取起初選錯 SDK 警告的 logger，第二次開窗原本重用了不可覆寫的日誌名，另有 PowerShell 本機碼頁輸出被當成 UTF-8。調整測試工具後分別複驗成功，未放行對外通訊，未改產品、預期或測資。

### 教學與排錯核對

- 檢查 20 份 Markdown 的 207 處相對連結、53 個錨點和 3 個既有圖片引用。對照程式核對 80 個設定鍵和 24 個命令動作。PowerShell 5.1 語法解析 25 段，Git Bash 語法檢查 16 段，退出 0。文件檢查器最初兩次把 Python 的 import 語句當成 CLI 動作，退出 1。修正解析對象後通過，沒有刪除文件命令。
- 164 個不同的絕對連結中，152 個沿用本專案前輪同址核對，含 9 個需互動的入口。12 個新增連結均屬本專案，核對 GitHub 討論、來源或實際 ZIP。發行草案的 main 教學入口目前仍指向開發版，合併後必須再確認已換成核准版本。未重新連線至外部服務或檢查登入後的畫面。
- 實跑 Windows 版本查詢、資料夾建立、Tk 示範模組、候選下載和摘要核對、安裝、首次設定、故障備援、更新與切回。以實際控制項、語言表與合成資料核對精靈分類、選單、備份狀態及保護提示。對照同步錯誤與本機拒絕案例核對排錯。第一次安裝 Python、實體桌面、遠端終端內容、第三方服務頁面、收費及真實連線未驗。開發用 editable install、Unix、容器及部署命令只核對文件或語法，不在本輪啟動。

### 既有證據分列

| 原回執 | 當時範圍 |
| --- | --- |
| [#12](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7833287807) | Linux/Xvfb 舊版 `63505bd`，387 通過，1 項 Windows 專屬略過。 |
| [#16](https://github.com/HaruLerrz/BotMenagerie/pull/16#issuecomment-7860936418) | 教學走查 `3192b6d`，Windows GUI 80 欄與模擬首次回覆，定向 191 通過、47 子測試通過。 |
| [#10](https://github.com/HaruLerrz/BotMenagerie/issues/10#issuecomment-7866152671) | `3a1c680`，76 通過、21 子測試通過。完整 788 通過、63 子測試通過。 |
| [#21](https://github.com/HaruLerrz/BotMenagerie/pull/21#issuecomment-7879802433) | `87c2fa0`，96/96、解析器 415 通過、相關 796 通過及 13 子測試通過。完整 1,108 通過及 63 子測試通過。 |
| [#21 原樣舊補測](https://github.com/HaruLerrz/BotMenagerie/pull/21#issuecomment-7879802433) | `extra_checks.py` 基準 633/633 → 候選 **631/633，2 失敗，退出 1**。兩題將已有單篇歸屬的四段連號文字預期為零字，實際各保留 147 字。本輪保留原始判定及同篇正例、無歸屬、資訊流和分篇負例，未把舊補測改記通過。 |

### 相依、授權與隱私

[本輪清單](DEPENDENCIES.csv) 列出實際核對的版本、角色、授權、檔案數及 METADATA 雜湊。Python 3.11 以上，預設 8 個直接、14 個間接相依。6 個建置工具與安裝器另列。wheel 的 38 筆 RECORD、sdist 的 82 檔、Windows ZIP 的 6 檔已核查。METADATA、PKG-INFO、`pyproject.toml`、模組及安裝版皆為 0.2.0。MIT [LICENSE](../../LICENSE) 在三包逐位元組相同。Windows ZIP 另含 [NOTICE](NOTICE.txt)。未內嵌相依環境。

- 比對執行相依授權資料 29 檔（3 份 NOTICE），建置相依 24 檔（2 份 NOTICE），另查 pip 26.3.1 的 42 份授權相關檔。清單的 METADATA 雜湊不代表套件下載檔雜湊。若另行散布環境或映像，須針對實包重核各項授權與通知。
- 沿用[前次選用套件、主機及公告檢查](../READINESS-2026-12-19.md)及[日期化清單](../DEPENDENCIES-2026-12-19.csv)。本輪未重新查外部弱點資料庫。舊的 Python、OpenSSL、SQLite 與安裝器可能有後續修補。實際連線及發行前，應核對有安全維護的主機與當時解析的相依。安裝工具升級不會替換系統 Python。
- 資產採明確清單。已檢查候選內容、文件差異與測試輸出邊界。無本機設定、SQLite、私人憑證、路徑、截圖或原始日誌進入本次新增交付。套件內預設角色與範本是公開原始碼的一部分。請只分享已遮蔽的結果。

<a name="human"></a>

## 交回監工與真人驗收

**目前阻擋發行**　仍需監工獨立複驗、總監裁定真人門檻與支援範圍，另行核准合併和正式發布。最終合併來源、版本標籤、正式附件及匿名下載都尚未驗收。[發布檢核](RELEASE.md)列出順序。以下步驟只供授權後操作，本輪未執行。

| 關聯 | 已有證據 | 最短真人複驗與界線 |
| --- | --- | --- |
| Refs [#10](https://github.com/HaruLerrz/BotMenagerie/issues/10) | 獨立環境安裝、升級、精靈、相依及授權 | 於實體桌面驗啟動與重開，檢查 Tcl/Tk 間歇性問題、鍵盤輸入與本機檔案隱私。新裝及既有設定各測一次。 |
| Refs [#13](https://github.com/HaruLerrz/BotMenagerie/issues/13) | 中英教學與模擬首次私人回覆 | 新帳號依教學從空白環境建立測試伺服器、最小權限與供應商設定，確認資格、費用與剩餘額度。停舊程序，`check` 後啟動，核對 `help`、`about`、`usage`，只送一次私人 `ask`，關網址及搜尋。確認自己收到相關回答及供應商用量。既有帳號可證明設定延續，不能證明新註冊或免費資格。 |
| Refs [#6](https://github.com/HaruLerrz/BotMenagerie/issues/6) | 模擬回答、SIGINT 及重開 | 沿用同一則真人回答，在 PowerShell 按 Ctrl+C，記錄退出碼及 10013、10022 或未關閉連線警告。待退出後同目錄重開，以 `help` 確認重新連線，不需再生成。 |
| Refs [#14](https://github.com/HaruLerrz/BotMenagerie/issues/14) | 新正文分篇與模擬傳輸。另有[較早單一組合的實測](https://github.com/HaruLerrz/BotMenagerie/pull/15#issuecomment-7858930511) | 另獲授權後才啟用兩個開關，重開並用 `about` 確認文字能力。以有權分享的公開靜態頁做一次私人明示讀取，逐字核對更正與來源。確認完畢還原開關。既有帳號升級可核對自訂群組、權限與用量，不能代表其他模型。 |
| Refs [#22](https://github.com/HaruLerrz/BotMenagerie/issues/22) | Windows 11 x64 與舊版 Linux 證據分列 | 後續追蹤 Windows 3.11、現行 Linux、macOS、Docker、原生 ARM64、Raspberry Pi、雲端與 SSH。未宣稱已覆蓋。 |
| Refs [#23](https://github.com/HaruLerrz/BotMenagerie/issues/23) | 13 個設定選項與模擬案例 | 各模型、端點、區域、身分驗證、進階工具與實際計費另驗。歷史測試不能保證其他組合。 |

本輪不接觸真人帳號、真實服務、付款、部署或現役資料。沒有發行、建立標籤、合併或結案。
