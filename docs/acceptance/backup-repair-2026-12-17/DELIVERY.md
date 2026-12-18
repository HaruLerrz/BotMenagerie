# 備份返修交付與 Muse 測試交接

**狀態：施工候選已交付，最終候選待 Muse 測試，尚未驗收。** 使用者將所有後續測試交由 Muse 虛擬電腦執行；Codex 不再控制本機桌面，也不再執行測試、建置、安裝或 GUI 操作。下列先前結果為中斷前的歷史證據，不能當作最新候選全部通過。

正式工單：[Mena #7795519149](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7795519149)、[Q栗 #7795523619](https://github.com/HaruLerrz/qli-discord-bot/pull/20#issuecomment-7795523619)。來源基線為 Mena `83224c63c8484af5a2380dc1856fcf8bcb96d32d`、Q栗 `fd03620d082755d2d18cb0912e3c0b8af592bd74`。正式 PR 交付回執固定本文件與程式碼所在的最終 SHA；Muse 應 checkout 該 SHA，記錄自己的 OS、Python、相依版本及所有實際命令。

## 原風險與修復

在基線以兩個虛構 Prompt 的 `Session` 實際重現：A 儲存產生備份，切換 `.env` 的 `PROMPT_FILE=B.txt`，B 的預演沒有寫檔，但正式回復允許 A 備份覆寫 B。詳見 [原始重現結果](baseline-cross-prompt-reproduction.json)，只保留雜湊與布林結果，沒有 Prompt 內容。

- 新 `setup_backups.py` 共用備份核心記錄 schema、類型、原始相對目標、應用程式 UTC 時鐘（含 `Z`）、儲存前／回復前原因、整份 SHA-256、大小。metadata 不使用 mtime 猜時間，也不視為防惡意本機檔案擁有者的簽章。
- 真正寫入前重新核對 Prompt 來源與目前選取。不同目標即使原內容相同也拒絕；匿名、損壞或不安全的備份拒絕直接回復，既有檔案保留。
- GUI／TUI／CLI 共用清單與比較 API。預設目前目標最新五筆有效備份，可查看全部；本輪沒有自動保留清除，未知／匿名／使用者保留檔案不刪除。
- GUI 預覽後才開放繼續回復，再明確確認目標與目前／備份版本；換選取或顯示全部會取消既有審閱。套用前再檢查已審閱兩端的 hash。
- `.env` 比較只列新增／修改／移除的 keys，未知自訂 key 的值也不顯示。Prompt 文字 diff 只供明確開啟的本機預覽，禁止放進公開 log、截圖或回執。
- 保留儲存前備份、回復前備份與撤銷、原子替換、並行修改拒絕、UTF-8／64 KiB／CRLF 保護。新增 Windows junction／reparse point 拒絕；Python 3.11 使用檔案屬性 fallback。
- `.env.setup-backup-*` 是精靈備份；`organize-env` 的 `.env.backup-*` 是另一套正確命名，文件已明確區分。
- 七個共享模組同步 Q栗；其來源固定 `system_prompt.txt`，未知 `PROMPT_FILE` 不切換來源。沒有修改 Q栗 Runtime、正式 Prompt 或 PR #19 名稱修正。

最後一次施工另讓 TUI 的「全部」清單明示跨目標、無效及匿名備份均禁止回復；這個最後修改未執行測試。Q栗又新增兩個原生備份瀏覽案例及 TUI 狀態斷言；兩 Repo 的 junction mock 補 `create=True`，以便在沒有 `Path.is_junction` 的 Python 3.11 建立 mock。這些最後測試程式修改亦待 Muse 執行。

## 歷史證據界線

[歷史執行摘要](historical-execution-summary.json) 記錄命令、數量及原始 log 雜湊；不同命令有重疊案例，不相加宣稱唯一總數。

| 中斷前已執行 | 結果 | 對最新候選的界線 |
| --- | --- | --- |
| 核心、既有 Prompt／model 定向 | 44 passed、21 subtests；exit 0 | 包含真 Windows NTFS junction；3.11 fallback 只有 mock，不是 3.11 真機 |
| Session／CLI／TUI 非原生選集 | 59 passed、21 subtests、2 deselected；exit 0 | 最後 TUI 狀態文字修改在此之後 |
| 新原生備份瀏覽 | 2 passed、11 deselected；exit 0 | 包含 560×480、兩語系、選取失效與 WM-close 取消；未完成實體 Escape 鍵驗收 |
| 既有 i18n／UI | 5 passed、1 skipped；該項獨立再跑 1 passed | 多次建立 Tk 的環境限制，沒有把略過藏成通過 |
| 既有非 Tk 設定相容回歸 | 42 passed、5 subtests；exit 0 | 與前述選集有重疊 |
| Q栗完整 setup unittest | 59／59 PASS，無 skip，exit 0，8.124 秒 | 最後 TUI 修改與新增兩案例之前；最新預期數量僅為靜態推算，不宣稱已通過 |
| 當時 wheel／sdist 安裝煙霧 | 各 15 個子程序符合預期（各 2 個安全拒絕 exit 2） | 最後 TUI 修改之前，不能作最新候選正式產物 |

[歷史封裝來源與雜湊](historical-package-provenance.json) 保留當時 26 個套件 Python 模組、LICENSE／資源／私密檔排除核對，以及當時兩個產物。它們不是本次最終候選 wheel／sdist；Muse 必須重建受修改影響的正式產物。

先前完整 Windows Runtime 355 passed＋47 subtests、1 skipped，再定向該項 1 passed；Q栗先前 31 passed，及既有乾淨安裝、GUI、授權／SBOM 結果，全部保留於 [Windows 驗收](../windows-2026-12-17/WINDOWS-ACCEPTANCE.md)。本返修沒有新增相依套件或修改依賴宣告；LICENSE／授權與 SBOM 沿用先前相依解析證據，最終新產物仍須核對內含授權與來源。

## Muse 執行範圍

先確認可讀取兩個 Private Repo 的指定候選；若無權限，使用經授權的安全交付來源，不能更改 Repo Visibility。虛擬電腦的 OS 及 Docker 能力尚未確認；Linux 結果不能代替 Windows 原生裝置結果。所有操作只在 Muse 自己的隔離 checkout、venv 和虛構資料，禁止連線正式服務。

Mena 沿用可用環境；若 Muse 環境缺依賴，才建立其隔離環境並安裝完整宣告 extras。以下 `python` 指 Muse 該隔離環境的 Python，不是使用者電腦的全域 Python。

```sh
python -m pytest -q tests/test_setup_backups.py tests/test_setup_backup_ui.py tests/test_setup_prompt.py tests/test_setup_model.py tests/test_setup_wizard.py
python -m pytest -q tests/test_setup_i18n.py tests/test_setup_ui_real.py
```

Linux 的 native UI 需有實際桌面或可用 Xvfb；如可用，第二組與新 browser case 由 `xvfb-run -a python -m pytest ...` 執行。逐一記錄 skip 與原因；多次 Tk 建立造成的失敗／略過，可在獨立程序執行該 case 並保留兩份結果。Windows junction 原生 case 在非 Windows 會略過，應明示未驗證。是否需要完整 Runtime 再跑由 Muse 根據失敗與變更影響決定，勿把舊完整結果改寫成最新全套通過。

原生 GUI 使用虛構的 A/B Prompt、七筆以上同目標備份、其他目標、匿名及損壞備份，驗證：

1. 預設五筆且 UTC／來源／類型／目標／原因可理解；查看全部包含其餘版本，不刪檔。
2. 預覽前不能繼續；換選取／顯示全部會清除審閱；不相符、匿名、無效項目不能回復。
3. `.env` 已知及未知機密只顯示 keys；Prompt diff 在本機可讀，回執不附其本文或截圖。
4. 取消／WM close／實體 Escape 均不寫檔；560×480 小窗捲動、欄表及底部確認按鈕可到達，繁中／英文一致。
5. 正確回復先顯示確切相對目標與版本，確認後才寫入；「回復前」備份能撤銷，CRLF bytes 原樣。
6. 預覽後另行修改目前檔或備份，套用須拒絕；虛構跨 Prompt A→B 與相同原 bytes 情境均拒絕。

TUI 檢查 `b` 與 `p → r`，包括 `a` 顯示全部的三種禁止狀態；Prompt 必須明確開啟本機 diff，再確認回復。CLI 檢查 `config-backups [--details] [--all]`、`prompt-backups [--all]`、兩種 `*-backup-preview` 及預演／`--apply` 分離合約。不得把一般清單與 restore 預演變成自動輸出 Prompt 本文。

## Muse 封裝與交付

新增模組及最後 TUI 變動影響封裝，應從指定最新 SHA 重新建置：

```sh
python -m build --outdir <isolated-dist>
```

在 Muse 的兩個隔離安裝環境各安裝該 wheel／sdist；可沿用其已隔離的環境。檢查 `pip check`、site-packages 來源、首次 `botmenagerie init --apply`、七共享模組及所有套件 Python 檔與候選來源、MIT `License-Expression`／`License-File`、LICENSE／persona／template，以及封裝沒有 `.env`、SQLite 或私人備份。可使用 [安裝備份煙霧腳本](scripts/installed-backup-smoke.py)：

```sh
<wheel-python> scripts/installed-backup-smoke.py wheel <private-result.json>
<sdist-python> scripts/installed-backup-smoke.py sdist <private-result.json>
```

上列路徑以本交接目錄為基準；腳本後續新增 POSIX console-script 路徑選擇，未由 Codex 再執行。結果只保存狀態與 metadata，不保存 Prompt diff。記錄最終 artifact 大小、SHA-256 與測試 SHA。

Q栗依 [其專用交接](https://github.com/HaruLerrz/qli-discord-bot/blob/review/qli-setup-clean-20261217/docs/acceptance/backup-repair-2026-12-17/MUSE-HANDOFF.md) 執行。七個 Git blobs 的交付紀錄見 [shared-modules.json](shared-modules.json)；Mena 的 `MANIFEST.sha256` 與 Q栗的 `SOURCE-SHA256.txt` 使用 Git canonical bytes。交付核對是靜態來源核對，沒有代替執行測試。

PR #19 `abf658153d84fe3845cbadddfb04d9a5003919af` 仍獨立；其整合可合併性及離線名稱相容回歸交 Muse 在 disposable checkout 驗證。禁止實際合併既有分支。Q4 PR #15／#21 未納入此次返修。

## 保留成果與未解除閘門

原工作目錄仍為 `feat/v0.2-capability-layer`／`1d05b852909f407abb745689f3f10f1f85372ace`，15 modified＋4 untracked。原索引 SHA-256 仍為 `55c203f288c6d522fd1610e119f801c533eff552cde976bfc572686d55cfdf11`；沒有將這批 dev1 `d256b9b` 內容混入返修。既有 venv、worktree、修復與歷史證據保留。

Windows ACL 仍依隔離目的目錄繼承，沒有變更全域設定；POSIX 新備份為 0600、Prompt 私有目錄 0700。最新 Linux 原生 UI、POSIX 模式、Python 3.11 真機與 macOS 仍需相應環境的實測證據。原本本機沒有 Docker Engine；UID10001／唯讀 rootfs／Prompt 掛載與重建尚未驗證。Muse 若有 Engine，可在隔離容器完成；沒有則如實保留缺口。

本輪 GUI 延續既有中性原生 Tk 視覺：awesome-design-md 的 Ollama 參考用於系統字型與簡單層級；awesome-design-systems 的 GOV.UK text-input／error-summary 原則用於清楚欄位與錯誤；open-design 的 form-validation／state-coverage／accessibility-baseline 用於可回復／禁止／待預覽／取消等狀態及小窗可達性。黑格爾式檢查以「能辨識會覆寫哪個版本並保留反悔」為每個欄與確認步驟的理由，沒有新增框架、外部字型或額外裝飾。這是參照與施工說明，最終可用性由 Muse 執行驗收。

沒有 Actions 執行、合併、部署、公開或正式環境操作的授權。PUBLICATION-READY 與擁有者公開核可仍是後續閘門；Muse 應將真實 SHA、命令、pass／fail／skip、限制及證據發布到對應 PR，不宣稱尚未執行的結果。
