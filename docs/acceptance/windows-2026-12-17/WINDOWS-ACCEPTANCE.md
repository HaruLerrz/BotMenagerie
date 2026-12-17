# BotMenagerie／Q栗｜Windows 本機驗收（2026-12-17）

> **Windows GUI 與本機安裝驗收完成，最終零失敗。** 最後完整 pytest 為 355 passed＋47 subtests、1 skipped；該項再定向 1 passed，沒有隱藏跳過或失敗。Docker／新增語系 Linux／macOS 限制如下，整體 PUBLICATION-READY 仍未解除；未合併、部署或公開。

## 固定來源與環境

| 項目 | 實際範圍 |
| --- | --- |
| Mena 基線 | PR #12，`4fd7a54b907253f50485c6900f8b4a74d8f6aa19`，`0.2.0.dev12` |
| Q栗基線 | PR #20，`83704fca923e2205d2e86ff5fa30d5ff07722d8f` |
| Q栗名稱修正 | PR #19，`abf658153d84fe3845cbadddfb04d9a5003919af` |
| 已驗證程式碼提交 | Mena `54b3babf73f2927ea9990eef8844d35a2697c404`；Q栗 `fd03620d082755d2d18cb0912e3c0b8af592bd74`。後續 Mena 僅增加本回執、證據與 manifest；最終 PR Head 見正式 PR 回執 |
| 作業系統／Python | Windows 11 build 26300／CPython 3.12.10 x64 |
| 完整測試相依 | `discord.py 2.7.1`、OpenCC `0.1.7`、pytest `9.2.0`；遞迴版本見 [授權表](LICENSES.md) |
| 隔離原則 | 既有兩個 Git worktree、獨立 venv 與合成資料；未讀取現役 Q栗 `.env`、SQLite、VPS 或 Docker volume |

正式範圍來自 [Windows 工單](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7793272313) 與 [繁中 GUI 補充工單](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7793977124)。以下命令中的 `<isolated>` 為隔離驗收根目錄，省略使用者本機路徑。

## 原工作目錄的 19 項差異

沿用本輪已完成的唯讀診斷：原分支 `feat/v0.2-capability-layer`，HEAD 為 `1d05b852909f407abb745689f3f10f1f85372ace`，15 個 modified 加 4 個 untracked，沒有 staged 差異。19 個差異檔逐 byte 對應既有 `d256b9b6272f1771d2fddac9bbca74544d63d58e`；該提交全部 33 個 tracked files 也與工作目錄一致，parent 正是原 HEAD。可確定工作檔為 dev1 快照、branch/index 停在 parent；無法僅憑 Git 證據認定是哪個人或程序放置檔案。

此批包含實際功能差異，並非只有換行。19 檔當時皆為 LF；警告來自既有 `core.autocrlf=true`。未清除、覆蓋、stash、reset、clean、提交或轉換原有檔案。主代理再次核對原索引 SHA-256 仍為 `55c203f288c6d522fd1610e119f801c533eff552cde976bfc572686d55cfdf11`；原分支及 19 項差異保留。

## 已保留的有效驗收

| 檢查 | 已執行結果 | 證據界線 |
| --- | --- | --- |
| Mena 初次完整 `python -m pytest -q` | 350 passed、47 subtests passed、1 failed；exit 1，26.92 秒 | 唯一失敗是 Windows `write_text` 建立 CRLF fixture，卻硬寫 LF expected；不是產品 Runtime stale-write 機制失效 |
| Prompt 定向修正回歸 | 13 passed、5 subtests passed；exit 0 | 明示 UTF-8 bytes，新增 CRLF 原樣備份／回復及換行外部變更仍須拒絕的保護 |
| 原完整 wheel／sdist | 完整來源建置、兩個乾淨 venv 分別安裝成功 | 不再以 Q6 的 subset wheel 代替完整套件；最終 GUI 修改後產物另列 |
| 原安裝煙霧測試 | 46 個子程序檢查成功：44 次 exit 0、2 次預期防覆蓋拒絕 exit 2 | `init` 預覽不寫檔、`init --apply` 78 keys＋persona、防覆蓋、保留既有 persona、設定與 Prompt 預覽／備份／回復、Runtime 下一次讀檔、site-packages 來源 |
| Windows 原生 PTY TUI | stdin 真正是 TTY；78 keys、驗證、BOT_NAME 編輯／保存、Prompt 全文編輯／備份、退出與下次 Runtime 讀入通過，exit 0 | 既有未受修改影響的英文 TUI 契約沿用；機密未出現在 transcript |
| Q栗 語系同步前回歸 | 30 tests passed、0 failures／skips，exit 0；另 7 個 CLI 子程序、25 assertions 通過 | 最後 modal 修正同步後數量與結果仍待主代理填入；舊證據保留 |

保留 Q6 的 [Linux Mena 回執](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7793193272)（setup-only 49 passed＋5 subtests、Xvfb 真 Tk）與 [Linux Q栗回執](https://github.com/HaruLerrz/qli-discord-bot/pull/20#issuecomment-7793194775)（25 passed）。它們仍是原 SHA 的有效證據，未重跑或否認；**不能視為新增 GUI 語系及 modal 行為的 Linux 驗證**。Q栗舊回執的 28 欄敘述需校正：舊模板實為 27 欄，本輪補入 `UI_LOCALE` 後才為 28 欄。

## 本輪修正範圍

- Dockerfile 的 COPY 清單補入根 `LICENSE`。以等價 COPY 內容實際建 wheel：修正前 LICENSE 項目 0、修正後 `dist-info/licenses/LICENSE` 1，兩次 exit 0；此為封裝證據，不冒稱 Docker Engine 通過。
- GUI 使用共用 `setup_i18n.py`，預設 `zh-TW`，沒有 `.env` 也顯示繁中。頂端語言入口及 canonical `UI_LOCALE` 欄一致，切換保留未保存欄位與 Prompt，保存後才持久化。設定 key、模型 ID、協定值維持原文。
- Mena 標題為產品中立名稱；Q栗由 Profile 固定名稱提供標題。Mena 78 欄、Q栗新 28 欄的分類、說明、Guild、Provider、Prompt、備份、狀態、確認與錯誤使用雙語資源。
- 小視窗保留可達的類別選單、原生分頁、捲軸／滾輪與焦點捲入。Prompt 操作採多列排列，新增預覽及選擇備份回復。
- 六份共享模組同步；補上未保存 `PROMPT_FILE` 時回復操作的拒絕保護，避免靜默回復舊選擇的檔案。確認框置中、預設取消／選擇焦點、避免重複 modal；主視窗縮放不改變子視窗說明寬度。
- r2 將英文 Prompt 的 `Response language` 標籤寬度由 12 調為 18，621×566 視窗實際完整顯示。

CLI／TUI 仍使用既有英文輸出契約。Q栗 `UI_LOCALE` 是共用 GUI 設定偏好，本輪沒有遷移其 Runtime、角色路徑、權限、額度、時區或 SQLite。原有 `system_prompt.txt` 仍為唯一現行角色檔案；修改不會自動重啟服務。

## Windows GUI 與最終回歸

人工驗收是主代理透過 `@oai/sky` 實際操作 Windows 原生視窗，並核對合成檔案 SHA-256；**不是以 mock 或全自動測試冒充人工操作**。逐項觀察、圖片雜湊及檔案紀錄見 [GUI-MANUAL.json](GUI-MANUAL.json)。交付審查另實際檢視下列 10 張圖片，並重讀最終合成檔與備份雜湊。未公開含本機絕對路徑的回復畫面。

| 檢查 | 實際結果 |
| --- | --- |
| Mena 首次 GUI、欄位與機密 | 已安裝 wheel 在無 `.env` 狀態預設繁中；78 欄、產品中立標題、Token 遮蔽。首次畫面為同輪較早版本，後續修改未改此預設行為 |
| 小視窗／焦點／中文 | 滾輪滾至 Guild，說明隨中文換行、輸入焦點可見、footer 可達；r2 621×566 英文 Prompt 頁完整顯示 `Response language` |
| Guild 編輯與保存 | 合成 single policy 由 owner-only／role 0 改為允許成員／role 404，暫存時 `.env` 保持原雜湊；英文保存確認只列 `GUILDS_JSON`、`UI_LOCALE`，確認後檔案與有效備份符合編輯結果 |
| Mena Prompt／預覽／關閉取消 | 實際輸入合成全文，預覽正確展開 `{{BOT_NAME}}` 且檔案未變；單次 Alt+F4 後按 Cancel，保留未保存編輯 |
| Mena Prompt 備份回復 | 確認保存後建立原版備份；選擇備份及確認回復，角色檔恢復原 SHA-256，保有原版及編輯版兩份備份 |
| Mena 英文持久化／設定回復 | 保存 `en`、乾淨關閉並重開仍為英文；GUI 回復有效 `.env` 備份後即恢復繁中與 owner-only。再切英文但未保存，透過關閉確認捨棄，最終 `.env` 與 Prompt 皆保持原 bytes |
| Q栗 GUI | 實際顯示「Q栗｜設定」、繁中 28 欄與機密遮蔽；Prompt 取消不寫檔／不建備份，確認保存及回復既有 `system_prompt.txt` 後原 bytes 恢復、備份 2 份。**Q栗人工英文切換未執行**；語言切換由共享真 Tk 自動回歸覆蓋 |
| r1 完整 Mena suite | **356 passed、47 subtests passed、0 failures／errors／skips，exit 0**（19.74 秒）；包含真 discord.py、OpenCC、Tk |
| r1 完整封裝／重新安裝 | 完整 wheel＋sdist 建置、重裝既有兩個隔離 venv、兩邊 `pip check`、46 子程序安裝回歸通過，保留 site-packages 與 78 keys 首次初始化證據 |
| r1 Q栗 suite | **31 passed，0 failures／skips，exit 0**；六份共享模組內容一致 |
| r2 焦點測試時序 | 保留 Mena 355 passed／1 failed＋47 subtests、Q栗 30 passed／1 failed 等早期結果。實測 focus_set 返回時 Windows 仍未非同步完成焦點更新；測試改為有界等待已映射、有 grab、且任意子控制項取得焦點後，保留原本精確 Cancel／Combobox 斷言。省略 focus_set 的故障注入仍被斷言抓到，未強制搶焦點或弱化斷言 |
| r2 最終串行 Mena／Q栗 suite | Mena完整：355 passed＋47 subtests、1 skipped、0 failures/errors，exit 0（21.65 秒）；唯一舊 Guild GUI probe skip 再定向：1 passed、0 skips，exit 0（0.97 秒）。Q栗：31 passed、0 failures/skips，exit 0（5.181 秒）。不把合併覆蓋說成單次 356／0 skip |
| r2 最終完整 wheel／sdist／安裝 | 兩種完整產物 build／重新安裝皆 exit 0，兩環境 pip check 通過；46 個真實子程序符合預期（44 exit 0、2 次預期防覆蓋拒絕 exit 2）。78 keys、persona、防覆蓋、備份回復、下次 Runtime 讀入與 site-packages 來源通過；雜湊見下表 |
| 最終 diff／manifest／SHA／PR head 回讀 | 程式碼已正常 fast-forward 推到原 PR #12／#20，GitHub Git tree 回讀六共享模組相同；原工作目錄 33/33 bytes、15 modified＋4 untracked、HEAD／branch／index 均保留，見 original-preservation.json。後續僅證據文件與 manifest 提交 |
| GitHub Actions | 已唯讀查核上述兩個程式碼 SHA：所有事件合計 0 runs；最終文件 Head 的即時核對附於 PR 正式回執。workflow 僅 workflow_dispatch，沒有啟動 Actions |

Mena 合成 `.env` 在 Guild 暫存前後及最終回復後均為 `641c86e2f8fc649b670841fceab9817e9a4a308df2218110eee68ee37a72b52c`；保存英文／新政策後的備份紀錄為 `79e1e6262dc6162a6cbb65212d98651143df93bb409e5a631cb86c4004d2b9ae`。Mena Prompt 原版及回復後為 `f78a0a3658b1642fbfb30a052b5a74f1bd53093676e56e986f5b558c65d6fa68`，編輯版為 `c762dd28b1d2aa88b0f051a403e251ebbe163209fa80710355ca34c6041a42e7`。Q栗原有 Prompt 及回復後為 `0b2e166523be829c8f5b8d2f1258be72413d12e5e9d3aa768e2f0ab8e826fa2a`；完整紀錄見 JSON，不公開 `.env` 內容。

### 實際截圖

| 圖片 | 觀察 |
| --- | --- |
| [01-mena-first-run-zh.jpg](screenshots/01-mena-first-run-zh.jpg) | 同輪較早版本：無 .env 首次開啟預設繁中，產品中立名稱與遮蔽欄位；後續修正未改此預設行為。 |
| [10-qli-zh-masked.jpg](screenshots/10-qli-zh-masked.jpg) | Q栗繁中設定：固定產品名稱、遮蔽Token及canonical UI_LOCALE；本輪28欄Profile。 |
| [12-qli-restore-confirm-zh.jpg](screenshots/12-qli-restore-confirm-zh.jpg) | Q栗Prompt回復前的繁中確認，對話框置中並保留取消入口。 |
| [21-mena-small-scroll-zh.jpg](screenshots/21-mena-small-scroll-zh.jpg) | Mena 611×566小視窗：已滾至Guild，中文說明換行，底部保存／回復／驗證仍可達。 |
| [22-mena-guild-zh.jpg](screenshots/22-mena-guild-zh.jpg) | 合成Guild政策編輯：允許成員、role 404，先暫存，仍須主視窗保存。 |
| [23-mena-save-confirm-en.jpg](screenshots/23-mena-save-confirm-en.jpg) | 英文保存確認只列變更key：GUILDS_JSON、UI_LOCALE，未顯示憑證值。 |
| [24-mena-cancel-close-en.jpg](screenshots/24-mena-cancel-close-en.jpg) | 英文關閉確認：Cancel保留未保存Prompt；此圖用於確認流程，不作r2文字寬度證據。 |
| [25-mena-prompt-preview-en.jpg](screenshots/25-mena-prompt-preview-en.jpg) | 有效Prompt預覽：BOT_NAME占位符已展開，預覽本身不寫入角色檔案。 |
| [26-mena-reopened-en.jpg](screenshots/26-mena-reopened-en.jpg) | 保存UI_LOCALE=en後關閉重開仍顯示英文，Token保持遮蔽。 |
| [28-mena-small-prompt-en.jpg](screenshots/28-mena-small-prompt-en.jpg) | 最新r2：621×566英文Prompt頁，Response language完整顯示，底部操作仍可達。 |

預期重現命令（實際執行結果以上表最終證據為準）：

```powershell
& '<isolated>/venv-runtime/Scripts/python.exe' -m pip install -e '.[test]'
& '<isolated>/venv-runtime/Scripts/python.exe' -m pytest -q
& '<isolated>/venv-runtime/Scripts/python.exe' -m build --outdir '<isolated>/evidence/dist-ready' .
& '<isolated>/venv-wheel/Scripts/python.exe' -m pip check
& '<isolated>/venv-sdist/Scripts/python.exe' -m pip check
# Q栗 worktree，使用 setup venv；不安裝另一套 Bot Runtime
& '<isolated-qli>/venv/Scripts/python.exe' -m unittest discover -s setup_tests -v
```


### 最終產物與對應程式碼

最終自動測試與 log 雜湊見 [validation-final.json](validation-final.json)，Q栗及六共享模組的逐檔結果見 [qli-final-summary.json](qli-final-summary.json)。

所有套件內 Python 來源與上述 Mena 程式碼提交的 Git blob 正規化後逐檔一致；sdist 內最終語系測試也相同。比對結果見 [package-provenance.json](package-provenance.json)。套件未內嵌其他 Bot 或機密設定。

| 產物 | Bytes | SHA-256 |
| --- | ---: | --- |
| `botmenagerie-0.2.0.dev12-py3-none-any.whl` | 114288 | `fdea6c7b98310ff34a9021d84099e7580d3a2cb7feabedb73e82c96a61e541b2` |
| `botmenagerie-0.2.0.dev12.tar.gz` | 161019 | `e535b38e7d9271b3a7cc7c170b1294decc04717334fb4149bff35a979a7c5609` |

原工作目錄最終 index SHA-256 仍為 `55c203f288c6d522fd1610e119f801c533eff552cde976bfc572686d55cfdf11`。PR #19 與最新 Q栗提交的虛擬 merge-tree exit 0，未實際合併。完整原始 log、安裝環境與產物保留本機；公開文件只收錄去識別化結果與雜湊。

## 授權與 SBOM

[授權查核摘要](licenses-summary.md)、[遞迴授權表](LICENSES.md)、[CSV](licenses.csv)、[CycloneDX 1.6 SBOM](sbom.cdx.json)、[原生元件](native-components.json)、[建置／安裝工具 vendoring](tool-vendors.json) 與 [cryptography source-lock 補充](cryptography-source-lock.json) 隨本文件交付。[檔案索引](evidence-index.json) 可逐項核對 SHA-256。

47 個實際 Python distributions 包含專案；base runtime 22、all 34、test 29、build 6、installer 1 的相依數不含專案，範圍互相重疊。另列 2 個實際探測的原生程式庫、來源關聯原生元件、33 個 Rust source/build crates 與 30 個 installer/build vendored components，未冒稱精確連結特性、作業系統或容器完整 SBOM。

專案 MIT；相依含 MIT／BSD／Apache／PSF／Python 歷史條款、certifi MPL-2.0 等。setuptools 所帶 autocommand 為 LGPL-3.0-or-later，屬建置工具，未包入 Mena wheel。此查核不把相依程式碼改標為 MIT。實際分發環境／容器仍須保留相應 LICENSE／NOTICE；專案 wheel 不內嵌整套相依套件。

完整 legal bundle 留在本機，未上傳含本機路徑的原始測試日誌或設定檔。[legal-bundle-index.json](legal-bundle-index.json) 記錄封存檔大小、SHA-256 與範圍。Windows `.env`／設定備份 ACL 繼承所在目錄；畫面機密遮蔽不等於檔案存取權限保證。

## 設計參照與具體採用

本輪主施工實際查閱的資料沿用同一對話記錄：

| 技能／資料 | 採用原則 |
| --- | --- |
| awesome-design-md：`ollama.md` | 中性底色、系統字型與清楚文字層次；保留原生 ttk，不引入品牌字型或行銷裝飾 |
| awesome-design-systems：[GOV.UK Text input](https://design-system.service.gov.uk/components/text-input/)、[Error summary](https://design-system.service.gov.uk/components/error-summary/) | 可見欄位標籤、清楚錯誤與回復路徑；不把網頁框架移入 Tk |
| open-design：`form-validation.md`、`accessibility-baseline.md` | 區分編輯、驗證、確認、保存、取消狀態；保留鍵盤與焦點可達性，依中文內容換行 |
| hegelian-design-reasoning | 整體目的為安全編輯本機設定；語言／分類入口支援操作，設定與 Prompt 分開保存，不暗中啟動服務或擴大 Runtime 遷移 |

## 剩餘限制與一次性核可

- **Docker runtime：BLOCKED。** 本機無可用 Engine；UID 10001、read-only rootfs、volume、Prompt rebuild／私有掛載權限仍需在隔離 Docker 主機實測。沒有安裝或啟動系統服務，沒有接觸既有 volume。
- **新增語系／modal 的 Linux/Xvfb：未驗證。** 本機沒有已安裝 WSL 發行版；保留原 Q6 Linux 證據，不冒稱它涵蓋新 UI。
- **macOS 原生 GUI：未驗證／best effort。** 沒有真機證據；不能宣稱跨平台全部通過。公開支援範圍須依實際驗證結果表述。
- **公開前擁有者核可仍必要。** 歷史作者 metadata 依既有工單列 LOW／owner-aware，保留歷史；未重跑既有 secrets/history 掃描，也未重寫或公開信箱。公開可見性、合併、部署與 release 均未在本輪授權中自動執行。

Windows GUI、完整 Runtime 回歸、正式套件／安裝、授權與共用精靈相容性已補齊本機可做項目。仍保留 Docker Engine、新語系 Linux/Xvfb、macOS 真機及擁有者公開核可界線；目前不能宣稱整體 PUBLICATION-READY。
