# Public Preview 驗收矩陣 / Readiness · 2026-12-19

**0.2.0.dev12 · MIT · Public Preview**　離線驗收通過。真人、其他平台與正式發版仍有獨立條件。Offline acceptance covers the pinned program below. A stable release needs separate approval.

[繁中安裝](GETTING-STARTED.zh-TW.md#install) · [English quickstart](QUICKSTART.en.md#2-install-in-an-empty-folder) · [Providers](PROVIDERS.md) · [配置](CONFIGURATION.md) · [Deployment](DEPLOY.md) · [Owner UAT](#owner-uat)

## Tested build / 版本辨識

同版號有多個提交。新安裝請使用下表的[程式來源](https://github.com/HaruLerrz/BotMenagerie/tree/3a1c680d6db627a2a52bd946f7fb18439763fc05)與教學內含雜湊的完整命令。文件提交與合併提交另見 [PR #18](https://github.com/HaruLerrz/BotMenagerie/pull/18)。Use the full archive hash in the guides. A version string alone cannot identify the tested code.

| Object | SHA / SHA-256 |
| --- | --- |
| Program commit | `3a1c680d6db627a2a52bd946f7fb18439763fc05` |
| GitHub ZIP · 138 files | `41a4b5fa6fffe514307bce639160cf0929b71617ff496e3d015261d1dd64e56d` |
| ZIP internal `MANIFEST.sha256` · 137 entries | `9089195a6bd5c8abfbacb4203b4d07511cab27247c2489d756690a52d9a12e2d` |
| Local sdist | `73bec801d4fa079236a4d9daa772bfe194efbdcccf665748ad28fcc1d8a11f2f` |
| Local wheel | `7407dfd432d2811aa0531504065128cf61fc92faf542e58154d15a22b26fcbf9` |

ZIP 已逐檔比對 Git 與內部清單。下載檔不符就停止，勿移除雜湊。sdist 與 wheel 僅為本次本機建置紀錄，未作公開發行。The ZIP pins source only. Resolved dependencies and rebuilt archives can differ.

## Offline verification / 離線驗證

Windows x64 · Python 3.12.10 · discord.py 2.7.1 · synthetic profiles, mock transports, no real account access. 本輪測試禁止外連，公開下載與公告查核另行執行。

| Check | Evidence / 判定 |
| --- | --- |
| Credential import | 原版回灌遮罩會把兩個憑證存成 `[set]`。新增測試修正前 2 失敗、1 通過。修正後預演和套用均拒絕，原檔與備份不變，省略欄位可保留原值。[Regression](../tests/test_masked_import.py) |
| Windows regression | **76 passed + 21 subtests** targeted. **788 passed + 63 subtests, 0 failed, 0 skipped** full suite, 52.83 s. Tk on an isolated non-input desktop. Includes CLI, TUI, backup scope, small windows, link policy and provider mocks. |
| Packaging | `python -m build --no-isolation`, offline wheel install into a fresh venv with 22 verified runtime dependencies, `python -m pip check`, `botmenagerie init --apply`, `botmenagerie check`. 33 source/build/wheel/install hashes matched including LICENSE. All 38 wheel entries accounted for. |
| Pinned ZIP | 另一全新 venv 用 pip 26.3.1 離線安裝已核對的 ZIP，預置建置與執行相依，停用索引、相依解析及建置隔離。`pip check`、版本、33 檔與初始化通過。No fresh online dependency resolution. |
| Setup | 80 欄，角色草稿與啟用、匯入、有效名稱、編輯、遮罩、設定與角色備份、預覽、回復及跨檔拒絕通過。13 個測試路徑的 ACL 未見對 Everyone、Authenticated Users、Users 或 Anonymous 的允許規則。Windows permissions depend on the actual parent ACL. No native file picker. |
| SDK / shutdown | Real OpenCC conversion and six local SDK commands. Mock sync and sockets. Four runs covered post-generation simulated interruption, read timeout, cancellation and simulated resume followed by timeout. Each closed the client, HTTP and database resources, reopened SQLite exclusively and passed integrity and counter checks. No 10022 observed. **No live Gateway or physical Ctrl+C.** |

重現完整套件可在獨立原始碼目錄[安裝測試相依](CONFIGURATION.md)，執行 `python -m pytest -q tests`。本次另隔離桌面與網路。定向範圍為 `test_masked_import`、`test_config`、`test_link_setup` 及 `test_setup_{wizard,model,prompt,backups}`。Targeted counts overlap the full suite.

## Prior evidence / 既有紀錄

| Evidence | Valid scope |
| --- | --- |
| [#12](https://github.com/HaruLerrz/BotMenagerie/pull/12#issuecomment-7833287807) | Earlier Linux/Xvfb wizard candidate `63505bd`, 387 passed, 1 Windows-only skip. 未重跑新版 Linux。 |
| [#15](https://github.com/HaruLerrz/BotMenagerie/pull/15#issuecomment-7858930511) | `e211311`, built-in 1min.AI `qwen3.7-flash`, six live model requests across six cases, four page GETs, 2,930 reported tokens. 模擬 Discord，早於新版取文，未核實實扣費用。三次 Windows 10022 清理警告待追蹤。 |
| [#16](https://github.com/HaruLerrz/BotMenagerie/pull/16#issuecomment-7860936418) | `3192b6d` Windows walkthrough, Tk 8.6.15, 560×480, zh-TW/English GUI, 80 fields, simulated reply. 保留既有初次操作證據，未冒稱新版真人走查。 |
| [#17](https://github.com/HaruLerrz/BotMenagerie/pull/17#issuecomment-7864780166) | `912b067` article extraction baseline, 785 passed + 63 subtests, 0 failed/skipped. Superseded here by the additional credential checks. |

## Issues and platform gates / 保留條件

| Issue | Remaining evidence | Authority / 所需條件 |
| --- | --- | --- |
| [#1](https://github.com/HaruLerrz/BotMenagerie/issues/1) | Windows 3.11、新版 Linux 3.11/3.12、macOS、64 位元 Raspberry Pi、ARM64、Azure/AWS/Google VM 與實際 Gateway 未全部驗證。 | 缺 Windows 3.11 隔離環境與相應測試主機。雲端與真人操作須另核准。 |
| [#3](https://github.com/HaruLerrz/BotMenagerie/issues/3) | 13 個設定已實作。其他端點、身分驗證、媒體、搜尋、工具、模型配額與帳務依 [matrix](PROVIDERS.md) 分開驗。 | Separate account and spending approval per live feature. 無須為首次驗收開 13 個帳號。 |
| [#6](https://github.com/HaruLerrz/BotMenagerie/issues/6) | [Earlier idle Gateway exit](https://github.com/HaruLerrz/BotMenagerie/issues/6#issuecomment-7729330891) on Windows dev11 r3 had no 10013. 真實生成後 Ctrl+C、重開、持久性和重連未驗。另記 10022。 | Owner UAT on Windows. Record any actual reconnect separately. |
| [#10](https://github.com/HaruLerrz/BotMenagerie/issues/10) | 角色檔可用相對路徑、輸入與編輯。原生挑選器仍缺。無本機 Docker 引擎，無已配置的 WSL Linux。 | 另定挑選器範圍。有引擎時隔離實測建置、UID 10001、唯讀根目錄、角色掛載、資料卷寫入、SQLite 重啟與清理。Final privacy, packaging and release approval reserved. |
| [#13](https://github.com/HaruLerrz/BotMenagerie/issues/13) | 新手從帳號資格、邀請、設定到第一則真實回覆。 | Owner UAT, verified free eligibility and consent. |
| [#14](https://github.com/HaruLerrz/BotMenagerie/issues/14) | 真人 Discord 明示讀取、引用來源與權限、交付結果待驗。其他自動選取組合和特定分享頁正文不作保證。 | Owner UAT first. Additional quote, site and model checks require their own permission. |

## Owner UAT

**待核准，尚未執行。** One private test app, one eligible provider and one synthetic conversation on Windows. Confirm free access, limits and permission for both model calls and one public page read first. Stop on any uncertain cost or unexpected result.

1. 按[新手教學](GETTING-STARTED.zh-TW.md)在新目錄完成安裝、邀請與設定。一個私人測試頻道，僅擁有者，沿用預設指令群組。關閉搜尋、互動模式、啟動模型檢查和網址讀取。記下供應商用量基準。執行 `botmenagerie check`，再執行 `botmenagerie run`。
2. Check `/menagerie help` and `usage`. 用 `/menagerie ask` 提一題虛構問題。選 `private=true`、`web=off`，不勾 `read_links`。核對首則回覆後按 Ctrl+C，確認返回命令列、程序結束，分開記錄 10013、10022 或其他錯誤。
3. 在同一設定目錄啟用 `EXTRA_ENABLED=true`、`URL_READ_ENABLED=true`、`URL_READ_MAX_LINKS=1`，保留 `SEARCH_ENABLED=false`。檢查、重開，核對 `usage` 延續。再以相同私人選項加 `read_links=true`，請求摘要 `https://example.org/`。核對來源、截斷狀態與回覆。無正文就記錄，勿重試或當作成功取文。
4. Compare `usage` and owner `usage_stats` with provider usage, accounting for time zones. 結束程序，還原測試開關。只回報版本、步驟、通過與否、計數及去識別錯誤碼。不提供憑證、帳號識別、內容或原始紀錄。自動選取及引用權限另驗，不假設服務支援。

English checklist · Use the [quickstart](QUICKSTART.en.md) with one owner-only channel and a free account. Keep search, auto tools and startup checks off. Record usage, get one private reply, then stop with Ctrl+C and verify exit. Enable explicit reading with limit 1, restart and verify counters. Request one public page privately. Check the source and truncation, compare local and provider counts, stop and restore the test settings. Report only redacted outcomes.

## Dependencies and licenses / 相依、授權與公告

**2026-12-19 snapshot** · [Resolved components and fixes](DEPENDENCIES-2026-12-19.csv) · [Project metadata](../pyproject.toml) · [License evidence](acceptance/windows-2026-12-17/LICENSES.md) · [Tool vendors](acceptance/windows-2026-12-17/tool-vendors.json)

- 依安裝 metadata、RECORD 與實際環境核對 46 個外部發行套件。一般執行 22 個（直接 8、間接 14），含 Bedrock 與 Vertex 共 34 個。Bedrock 7、Vertex 6、測試 8、建置 6、安裝器 1，角色可重疊。另列 30 個工具內附元件。CSV `direct_for` lists root requirements or tools for each role. Blank means indirect or vendored. `build` and `pip` are local tools.
- [MIT](../LICENSE) 已隨 wheel 和 sdist 保留。wheel 未內嵌這些 Python 相依。核對 5,470 筆檔案雜湊、76 份授權相關檔案，含 7 個套件的 8 份 NOTICE。若另行散布環境或映像，需依實包附授權、著作權與適用通知，並檢查修改標示及原始碼義務，尤其是 [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) 與 certifi 的 [MPL 2.0](https://www.mozilla.org/en-US/MPL/2.0/FAQ/)。建置工具 setuptools 另含 LGPL-3.0-or-later 的 autocommand。若散布建置環境，須另核對該元件的授權與對應原始碼交付。The earlier SBOM covers its own build. Rebuild the inventory for each distribution.
- Version lookups used [OSV](https://google.github.io/osv.dev/post-v1-querybatch/) and [PyPI](https://docs.pypi.org/api/json/) for public names and exact versions. OSV covered 76 Python versions plus [33 source-lock crates](acceptance/windows-2026-12-17/cryptography-source-lock.json). PyPI cross-checked 76. No queried Python release was marked yanked. 44 advisory identifiers resolved to 23 distinct GHSA entries. CSV `GHSA@fixed_in` records the upstream fix per entry. No advisory matches by version for the 34 runtime/optional packages, test or build packages, setuptools vendors or source-lock crates. **This is neither exploit confirmation nor a permanent clearance.**

| 工具及命中 / Installer scope | 條件、修補與適用性 / Conditions and disposition |
| --- | --- |
| pip 25.0.1 · 6 | 不可信的壓縮檔、wheel 路徑與入口名稱、安裝後更新檢查、索引下載網址。上游修補版本 25.3–26.2.0，詳見 CSV。[tar fallback](https://github.com/advisories/GHSA-4xh5-x5gv-qwph) 另取決於 Python 是否支援資料過濾，本機有此功能。本輪舊版只在隔離環境安裝已核對的本機檔案，關閉版本檢查。 |
| pip vendor network stack · 11 | requests 2.32.3、certifi 2024.8.30、idna 3.10、urllib3 1.26.20。特殊網址、憑證信任、代理、重新導向及回應解壓等條件。安裝工具內部版本與應用程式解析版本分列。 |
| pip vendor processing · 3 | Pygments 2.18.0 的特定詞法分析及 msgpack 1.1.0 的異常解包。舊安裝器只見 msgpack Python 實作，未見 C 擴充。 |
| pip vendor setuptools 70.3.0 · 3 | 上游涉及套件下載、來源打包與舊式安裝。實查兩版 pip 僅含 `pkg_resources` 子集，未見相關完整 setuptools 模組。實際建置用 setuptools 84.2.1。不要將版本比對視為已確認可觸發。 |

**Installation / 安裝處置**　教學在新 venv 要求 pip 26.3.1 以上，未更動專案相依或系統工具。實查 26.3.1 本體無版本命中，18 個內附識別中僅剩上述 setuptools 子集的 3 筆上游比對。Use a trusted index and maintained installer. Do not patch vendor directories by hand. See [secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/) and the [index URL advisory](https://github.com/advisories/GHSA-qwm4-qh6w-59xr). Ranges in the project and tutorial can resolve differently later.

[Native evidence](acceptance/windows-2026-12-17/native-components.json) · 13 binary hashes matched. Earlier probes identify OpenSSL 4.1.1 in cryptography and a customized libopus 1.3.1 build. [OpenSSL 4.1 notices](https://openssl-library.org/news/vulnerabilities-4.1/) reviewed here list fixes in 4.1.1. The aiohttp source identifies llhttp 9.4.2. [Upstream 9.4.3](https://github.com/nodejs/llhttp/releases) changed empty transfer-encoding handling. Binary applicability is unverified. libffi linkage, exact compiled crates, patched native code, system libraries, container layers and future resolutions need separate review.

**Host runtime / 主機環境**　驗收用 Python 3.12.10 的標準庫回報 OpenSSL 3.0.16、SQLite 3.49.1。它們與上述 wheel 元件分開。[Python 3.12.16](https://www.python.org/downloads/release/python-31216/) 有後續安全修補，3.12 已進入僅提供原始碼安全更新階段。[OpenSSL 3.0 公告](https://openssl-library.org/news/vulnerabilities-3.0/)有晚於此測試版本的修補。[SQLite 公告](https://www.sqlite.org/cves.html)中的 CVE-2025-6965 修於 3.50.2，涉及可注入任意 SQL 的情境。本程式使用本機資料庫，勿匯入不可信的資料檔。Use maintained, patched interpreter builds before connecting real accounts. A pip upgrade does not update these libraries. Version comparisons alone cannot establish backports or exploitability. Recheck the target runtime before release.

## Public scope / 公開安全範圍

合併前基線掃描涵蓋 11 個分支、1 個標籤、10 個 PR head 可達的 75 個提交、220 棵樹與 464 個 blob，以及 17 個討論主題、95 則留言、1 個既有預覽版本及 2 份附件。另核對 10 份 JPEG 的容器與 metadata、現有附件雜湊、候選差異和本機套件。新內容不含實際設定、測試原文紀錄或新增圖片。

Baseline counts precede this PR. New objects are checked separately for credentials, personal details, paths, links and public noreply attribution. Historical context was left in place. Deleted or unreachable objects, third-party copies, hidden discussions, external destinations and a full visual audit of historical images fall outside this review. The workflow remains manual only. Recheck the exact release candidate before publication.
