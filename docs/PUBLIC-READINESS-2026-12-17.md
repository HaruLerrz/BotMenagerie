# BotMenagerie｜公開準備與安全驗收閘門（2026-12-17）

> Windows 補驗、繁中 GUI、完整封裝與授權的最新證據集中於 [Windows 驗收回執](acceptance/windows-2026-12-17/WINDOWS-ACCEPTANCE.md)。以下保留前輪執行紀錄；其中缺少 Python 相依、完整 wheel／sdist、Windows GUI 等舊限制，不應直接當成後續候選的現況。Docker、各平台與公開核可的最終狀態請依最新回執逐項核對。

> **候選版本 / Candidate only.** 此表記錄已實讀、實測、仍待實測與需要總監核可的事項。Repository 應維持 **Private**，不得憑本文件擅自公開。
>
> 重整後施工： [PR #12](https://github.com/HaruLerrz/BotMenagerie/pull/12)，由乾淨 main `08279d49ce75b13b8270865142149a3c704a447c` 建立。舊 [PR #11](https://github.com/HaruLerrz/BotMenagerie/pull/11) 已關閉且保留全部討論、分支、提交。Q栗轉接另見 [Q栗 PR #20](https://github.com/HaruLerrz/qli-discord-bot/pull/20)。

## 1. 已核實的基礎事實

- GitHub 遠端的 `LICENSE` 已實讀：MIT License，版權標示為「2026 BotMenagerie contributors」。
- `pyproject.toml`：`botmenagerie 0.2.0.dev12`、Python >=3.11、MIT，使用 setuptools、wheel；直接執行期依賴：`discord.py`、`httpx`、`python-dotenv`、`tzdata`、`openpyxl`、`defusedxml`、`opencc-python-reimplemented`；選用 `boto3`／`google-auth`。
- 公開 PyPI 授權資料的**初步核對**：`discord.py` MIT、`httpx` BSD、`openpyxl` MIT、`tzdata` Apache-2.0、`opencc-python-reimplemented` Apache 授權；`defusedxml` 官方說明參照 PSF 授權。後續仍需對**實際解析安裝版本、遞迴依賴與 wheel 內 notice**另做機器可核對的授權清單。
- 候選 Git tree 為完整文字來源與設定模板；沒有將 `.env`、現役 Token 或 Q栗部署備份加入新 PR。增量檢查 `setup_prompt.py`、`setup_wizard.py`、`tests/test_setup_prompt.py`、`docs/SETUP-PROMPT.md`，常見 Token 格式、私人主機名稱及 email 特徵皆無命中。此項是**有限模式的增量掃描**，不能取代完整秘密掃描。
- 舊 PR #11 先前對當時 69/69 個當前 Git blob 完成第一輪特徵檢查，回執保留 [此處](https://github.com/HaruLerrz/BotMenagerie/pull/11#issuecomment-7779427649)；重整未重跑相同內容的掃描。

官方核對入口：[discord.py](https://pypi.org/project/discord.py/)、[httpx](https://pypi.org/project/httpx/)、[python-dotenv](https://pypi.org/project/python-dotenv/)、[tzdata](https://pypi.org/project/tzdata/)、[openpyxl](https://pypi.org/project/openpyxl/)、[defusedxml](https://pypi.org/project/defusedxml/)、[OpenCC Python](https://pypi.org/project/opencc-python-reimplemented/)。

## 2. 已知歷史作者資訊及尚待完成的發布門檻

- **歷史作者／提交者信箱（已知、低優先、使用者知情）**：可達提交 `419f0f48553e045bbb5c4d60ca7e6828cc7aff01` 的 Git author/committer metadata 使用非 noreply 電子郵件；GitHub 將作者關聯至專案擁有者 `HaruLerrz`。截至本輪唯讀盤點，8 個 branches 可達的 53 個不同提交只有這一個作者採用一般郵件地址；未在此發現第三人作者信箱。依 [2026-12-17 補充工單](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7792534985)，本風險已由總監知悉、可評估，**本期不要求 Git history rewrite**；公開前仍須對包括原始 metadata 的可見範圍取得總監一次性核可。勿公開信箱字串，亦勿把 `.mailmap` 當作刪除原始 metadata 的證據。
- **依賴與相依授權**：已取得直接依賴的初步授權類型，仍須以實際安裝的完整依賴樹核實、產生可追溯 SBOM／授權表，檢查分發的著作權／NOTICE 條款與新增檔案來源。
- **套件中繼資料**：目前 已完成 PEP 639 `license = "MIT"`、`license-files = ["LICENSE"]`，並將 build backend 最低需求設為 `setuptools>=77.0.3`。隔離子集合 wheel metadata 2.4 已驗證輸出 `License-Expression: MIT`、`License-File: LICENSE`，wheel 內確實含 LICENSE。仍須完成**全候選套件** wheel/sdist 與實際相依依賴安裝驗證。
- **歷史／附件**：本輪沒有重新掃描不可見或尚未枚舉的所有 Git 物件、tags、issues 附件、Release；發現確切敏感項目時須先處理，再考慮公開。

- **歷史 Git 內容特徵稽核**：本輪枚舉 8 條分支的 53 筆不重複可達提交，逐一讀取各提交的檔案新增行並檢查常見 API Token／Discord Token 形態與一般個人郵件服務字串；未發現新增內容中的具體高風險金鑰匹配。早前兩筆「email」鬆散規則命中是 `@pytest.mark`，屬測試程式語法。此範圍為 GitHub 提供的文字 patch，無法保證不可見物件／二進位檔／不符合模式的秘密完全不存在；同時沿用先前目前來源的 69/69 blobs 特徵掃描。

## 3. 功能驗收矩陣

| 項目 | 已取得證據 | 尚需 |
| --- | --- | --- |
| 共用精靈原始碼 | 五個 `setup_*.py` 與 Q栗 PR #20 的 Git blob SHA 一致；本輪用 exact Git blob 模組於 Python 3.13 隔離執行 | Mena 全依賴 Runtime 回歸與各桌面系統實測 |
| Prompt 寫入／回復 | 共同 `setup_prompt.py` 的**相同 Git blob**在隔離 Python 環境通過 6 項檔案測試：預覽、原子備份、回復、路徑拒絕、並行修改、無效資料 | GUI／TUI／CLI 實機整合、下一次啟動是否讀到新檔 |
| `.env` 編輯／回復 | 本輪 exact-blob setup suite 共 49 passed + 5 subtests，含 `.env` preview、備份回復、CLI 寫入／遮蔽、Guild、Prompt；Q栗 PR #20 `unittest discover -s setup_tests -v` 25 passed | 以完整 Runtime 依賴執行全 pytest、UI 實機與真實配置回歸 |
| Guild／Provider | 共用 structured editor、runtime `parse_guilds` 轉接、GUI/TUI/CLI 入口與測試原始碼已回收 | 全模式實測、舊設定遷移等價、負向權限驗證 |
| Docker／VPS | 已核對 Dockerfile 的 `COPY --chmod=0444 persona.txt`、UID10001；本機 `setpriv` 檢查 0700/0600 目錄對 UID10001 不可讀，改權限／擁有者後才可讀 | Docker Engine/Compose 實際 build 和容器掛載驗收，且需驗證 Prompt 修改後重建映像 |
| Windows／macOS／Linux GUI | 同一份 tkinter GUI 原始碼 | 三種桌面環境實際顯示、焦點、捲動、遮蔽、儲存操作 |
| Repository／CI | 本輪 GitHub PR 為 Draft、Private；工作分支 workflow 限定手動 | 各最新 Head 再核對 cloud workflow 0 次 |

## 4. 本輪測試、安裝與限制（2026-12-17）

- Python 3.13.5 / Linux 隔離環境，五份共享模組及六份實際候選測試檔的 Git blob SHA 驗證一致。`PYTHONPATH=<isolated>/src python -m pytest -q <isolated>/tests`（setup-only）→ **49 passed、5 subtests passed，exit 0**；此份不包含 Mena 整套 Runtime 測試。
- Q栗 C 線相同共享模組與 exact-blob `setup_qli.py` / `setup_tests`：`python -m unittest discover -s setup_tests -v` → **25 passed，exit 0**；未連線真實 Discord 或 AI。
- 本輪 wheel first-run 已以精簡、與候選來源 SHA 一致的 package-data/bootstrap 子集合完成 wheel 建置與安裝煙霧測試，新增預設 `persona.txt` 包含在 wheel 且 `init_profile --apply` 可以落地 78 個設定欄位；**不是完整 BotMenagerie 候選的 wheel/sdist 結案**。
- 目前此隔離執行環境缺少 `discord.py` 與 `opencc-python-reimplemented`，且無對外套件下載與 Docker Engine，因此**全 Runtime pytest、完整相依依賴樹/SBOM、完整 wheel/sdist 安裝及真實 Docker 構建仍 BLOCKED**，請勿宣稱通過或 PUBLICATION-READY。本輪已使用 Linux Xvfb/Tkinter 8.6 實際啟動視窗並完成 Prompt 按鈕改寫與備份、Discord Guild 結構化視窗「新增 → 預覽 → 儲存」事件流程；`test_setup_ui_real.py` 已納入回歸。Windows/macOS 原生 GUI 尚未實測。
- Mena README 的 `dev8` 標示已對齊 `dev12`；新增 package resource 預設 Persona 與 `botmenagerie init --apply` 安全首次安裝流程。Git checkout 更新檔案與 Docker 內嵌角色檔的套用規則見部署文件。

## 5. 完成與核可界線

只有完成功能與安裝驗收、具體敏感資訊處理、依賴／授權檢查及發布前 diff 審查，才可將候選標為 PUBLICATION-READY；已知歷史作者 metadata 依本輪低優先級處理，最終公開時由總監一次性核可其可見範圍。任何歷史改寫、預設分支重定向、合併、公開可見性變更及正式部署，都不得因本文件而自動執行。

Q栗全面改為 Mena Runtime 是**另一期架構遷移**；本期只維護設定介面與通用安全機制，保留現役 Q栗資料與服務。
