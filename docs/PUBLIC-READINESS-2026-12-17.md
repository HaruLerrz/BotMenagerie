# BotMenagerie｜公開準備與安全驗收閘門（2026-12-17）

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

## 2. 已知公開風險（仍為阻擋條件）

- **Git 歷史作者／提交者信箱**：可達歷史提交 `419f0f48553e045bbb5c4d60ca7e6828cc7aff01` 含一般個人郵件服務的真實 metadata。原始信箱不得轉貼至公開 issue、文件或測試紀錄。保留舊 PR #11 的[正式發現紀錄](https://github.com/HaruLerrz/BotMenagerie/pull/11#issuecomment-7779386595)及相關安全回執。使用者尚未授權公開曝露或進行會改變 SHA 的歷史重寫。**勿使用 `.mailmap` 冒充原始 Git metadata 已清除。**
- **依賴與相依授權**：已取得直接依賴的初步授權類型，仍須以實際安裝的完整依賴樹核實、產生可追溯 SBOM／授權表，檢查分發的著作權／NOTICE 條款與新增檔案來源。
- **套件中繼資料**：目前 `license = {text = "MIT"}` 採用已被 Python Packaging Guide 標為過時的表述。是否切換 SPDX `license = "MIT"` 與 setuptools build-version 範圍，須以實際 wheel/sdist 建置測試決定，避免為消警示破壞安裝相容性。
- **歷史／附件**：本輪沒有重新掃描不可見或尚未枚舉的所有 Git 物件、tags、issues 附件、Release；發現確切敏感項目時須先處理，再考慮公開。

## 3. 功能驗收矩陣

| 項目 | 已取得證據 | 尚需 |
| --- | --- | --- |
| 共用精靈原始碼 | 五個 `setup_*.py` 與 Q栗 PR #20 的 Git blob SHA 一致 | 實際同步建置、跨 Profile 回歸 |
| Prompt 寫入／回復 | 共同 `setup_prompt.py` 的**相同 Git blob**在隔離 Python 環境通過 6 項檔案測試：預覽、原子備份、回復、路徑拒絕、並行修改、無效資料 | GUI／TUI／CLI 實機整合、下一次啟動是否讀到新檔 |
| `.env` 編輯／回復 | `setup_model.py` 有保留原格式、預覽與原子備份機制，並已新增 CLI／GUI／TUI 回復測試原始碼 | 在完整安裝環境執行本輪全部 pytest／負向測試 |
| Guild／Provider | 共用 structured editor、runtime `parse_guilds` 轉接、GUI/TUI/CLI 入口與測試原始碼已回收 | 全模式實測、舊設定遷移等價、負向權限驗證 |
| Docker／VPS | Compose 維持預設映像；自訂 Prompt 的唯讀覆寫是**選用** | Docker UID 10001 實際讀權、無桌面 SSH TUI／CLI |
| Windows／macOS／Linux GUI | 同一份 tkinter GUI 原始碼 | 三種桌面環境實際顯示、焦點、捲動、遮蔽、儲存操作 |
| Repository／CI | 本輪 GitHub PR 為 Draft、Private；工作分支 workflow 限定手動 | 各最新 Head 再核對 cloud workflow 0 次 |

## 4. 完成與核可界線

只有完成功能與安裝驗收、隱私風險處置、依賴／授權檢查及發布前 diff 審查，才可請總監核可公開。任何歷史改寫、預設分支重定向、合併、公開可見性變更及正式部署，都不得因本文件而自動執行。

Q栗全面改為 Mena Runtime 是**另一期架構遷移**；本期只維護設定介面與通用安全機制，保留現役 Q栗資料與服務。
