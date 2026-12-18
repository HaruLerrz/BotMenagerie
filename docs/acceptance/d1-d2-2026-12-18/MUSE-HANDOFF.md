# D1／D2 定向返修施工交付

**本文件是施工交付，尚未由 Muse 複驗；Mena Public Preview 的 FAIL＋INCOMPLETE 狀態未解除。** Codex 本輪沒有執行測試、Tk／桌面操作、build、pip 或服務。監工先審查 diff，再交 Muse 在其獨立環境驗收。

正式工單：[Mena #7798386725](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7798386725)、[Q栗 #7798391171](https://github.com/HaruLerrz/qli-discord-bot/pull/20#issuecomment-7798391171)。施工基線為 Mena `82d12392b4a8ac80558bc5cfc5cd24d5fc2059de`、Q栗 `aed19a5f5ab3648bc1b4367c7eae37bd47d86475`；新候選 SHA 由兩個原 PR 正式交付回執固定。

## 問題來源與證據界線

Codex 實讀了上述 GitHub 工單、最新 PR Head 與對應程式碼；本輪未取得 Muse 的原始 `REPORT.md`／raw logs。以下執行數字**歸屬監工工單所引用的 Muse 報告**，不是 Codex 本輪測試：Ubuntu 24.04.5、CPython 3.12.3、Tk 8.6＋Xvfb，`xvfb-run -a pytest -q -rs` 為 385 passed、2 failed、1 skipped（Windows junction）、63 subtests、exit 1；備份安全／CLI／TUI 探針 23/23、wheel／sdist 與各 15 個安裝 smoke PASS。初次 proxy 環境污染造成的 httpx 失敗不列為產品缺陷。

D1 的兩個失敗參數為 `prompt/en`、`env/zh-TW`，均在 560×480 下，底部「繼續回復」被擠出約 47px。這與基線 `_gui_backup_browser()` 依序 pack 說明、固定列數清單、預覽、狀態，最後才 pack 操作列的結構吻合。

## D1 的最小結構修正

- 對話框改為兩列 grid：上列分配剩餘空間給可縮小的內容 viewport，下列保留取消／檢視差異／繼續回復操作列。操作列不在 Canvas／內容捲動範圍內。
- 原說明、清單、版本、diff 與狀態移至內容 viewport；文字依 Canvas 寬度換行，高度增加成為可捲動內容，不再推擠 footer。沒有把視窗最小尺寸拉大，`minsize(560, 440)` 原樣保留。
- Treeview 與 Text 的獨立水平／垂直 scrollbar 保留；此 dialog 的外層 wheel handler 不攔截內層清單、文字與 scrollbar。
- Tab 焦點進入內容控制項時自動 reveal；檢視差異後 reveal 預覽，拒絕或錯誤時 reveal 狀態。底部按鈕仍保持原有動作與禁用規則。
- `_scroll_form()` 新增可選的 `independent_scroll`，舊呼叫預設行為不變；reveal 支援既有 FocusIn event 及此 dialog 明確指定的 widget。

原 `tests/test_setup_backup_ui.py`、Q栗測試檔及所有 assertions 均未修改，特別保留：

```python
dialog.geometry('560x480')
assert restore.winfo_rooty() + restore.winfo_height() <= dialog.winfo_rooty() + dialog.winfo_height()
```

來源綁定、metadata、匿名／損壞／跨目標拒絕、預覽失效、hash 再檢查、回復前備份、遮蔽與取消 callbacks 沒有改寫。六個其他共享模組與基線相同；七個同步 Git blobs 見 [shared-modules.json](shared-modules.json)。

## D2 的適用範圍

`organize-env` 明確定位為 **repository-checkout 專用整理工具**，工作目錄必須有一般檔案 `.env` 和 `.env.example`，排序目錄取自後者。CLI `--help`、既有安全 guard 的錯誤訊息，以及中英文入門、設定、部署與精靈文件已對齊。

wheel 的 `init --apply` 維持只建立 `.env`／`persona.txt`、保留既有檔案。安裝版設定由共用 GUI／TUI／CLI 管理；不新增 `.env.example`、封裝模板 fallback 或排序行為。organizer 的檔案檢查條件、演算法與 init 功能均未改。兩個入門頁也依已核實現況標示 Public Preview／穩定版待驗收，沒有變更 Repository visibility。

## Muse 複驗順序

先 checkout 回執固定的新 SHA，記錄 OS／Python／Tk／Xvfb／字型與縮放。沿用已知可用的隔離 Ubuntu 環境及虛構資料，保留原始結果；若有 proxy 問題先獨立記錄其環境成因，不放寬產品斷言。

```sh
xvfb-run -a python -m pytest -q -rs tests/test_setup_backup_ui.py::test_native_backup_browser_review_states_small_window_and_cancel
xvfb-run -a python -m pytest -q -rs tests/test_setup_backup_ui.py tests/test_setup_i18n.py tests/test_setup_ui_real.py
xvfb-run -a python -m pytest -q -rs
```

原兩參數必須先通過。另記錄三個底部按鈕的完整 bounds、mapped、可點與可聚焦；縮至 560×480，檢查繁中／英文與長 metadata、外層內容捲動、內層 Treeview／Text 捲動、Tab／Shift+Tab reveal、預覽及錯誤 reveal。確認原本預覽前禁用、換選取／查看全部失效、匿名／跨目標／損壞拒絕、機密遮蔽，以及關閉取消不寫入仍成立。實體 Escape 的環境證據仍需獨立記錄，不能把 callback 檢查當真實按鍵。

D2 定向：

```sh
python -m pytest -q tests/test_env_organizer.py
python -m botmenagerie.cli --help
```

在隔離 checkout 有 `.env`＋`.env.example` 時保留原整理／預演／備份語意。對 wheel／sdist 的影響只需覆蓋新來源與 help/error 文字：從新 SHA 建置並安裝至隔離環境，確認含新 wizard、MIT/LICENSE 與既有資源；fresh `init --apply` 後，`organize-env` 和 `organize-env --apply` 在缺少 `.env.example` 時都 exit 2、給清楚指引、檔案完全不變。不要補模板來掩蓋產品適用範圍。

既有 23/23 安全探針、CLI／TUI、封裝與安裝證據保留，不因版面問題推倒重測整套核心或授權稽核；沒有新依賴。本輪受影響檢查及完整 Ubuntu GUI suite 的真實數量由 Muse 回報，**不把預期 387 passed 寫成結果**。

Q栗僅同步同一個 wizard blob，Profile／固定 `system_prompt.txt`／Runtime／PR #19 均不改。Muse 尚未取得 Q栗 Private 來源；不能把 Mena 的 GUI 失敗或未測修正寫成 Q栗已失敗或已通過。Q栗獨立來源與驗收仍依監工授權交付另行處理，本輪不公開或製作額外私有來源包。

## 設計參照與仍有的缺口

沿用原生 Tk、系統字型和既有視覺。awesome-design-md 的 Ollama 參考只沿用簡單層級與系統文字；awesome-design-systems 的 [GOV.UK Button](https://design-system.service.gov.uk/components/button/) 用於保持清楚的動作與主次；open-design 的 accessibility-baseline／state-coverage 用於鍵盤可達與長文字邊界，另參照 [W3C modal dialog](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/examples/dialog/) 的焦點可見原則。這些 web 規則只轉譯原則，沒有宣稱 native Tk 已獲 web 可近用性認證。

黑格爾式位置檢查的決定是：決策操作屬於固定 footer，變動高度的說明與版本屬於可捲動內容。若只有提高 minsize，原 560×480 需求會被撤掉；故保持原尺寸與嚴格斷言，讓 Muse 實測判斷修正是否成立。

Docker、Windows 原生、macOS、Python 3.11 真機、實體 Escape、Discord／LLM run、Q栗獨立驗收及 PR #19 相容仍保留各自環境缺口。Mena 已是 Public Preview；正式穩定版／PUBLICATION-READY 未簽收。兩個 PR 仍 Draft；本輪不觸發 Actions、不合併、不部署、不切可見性、不 force-push、不混入 Q4 #15／#21。
