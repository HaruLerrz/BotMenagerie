# BotMenagerie v0.3.1

[繁中入門](../GETTING-STARTED.zh-TW.md#install) · [English](#english) · [Windows 下載校驗、更新與切回](../WINDOWS-UPDATE.md) · [重建與驗證](README.md)

## 這次修正了什麼

- **權限中途改變。** 等待回覆或報表時，程式會再次確認伺服器是否仍可用。若已偵測到撤權、移除或實例更換，便停止後續傳送與寫入。已送出的內容和實際發生的計量無法撤回。
- **長問題與取文。** 明示讀取網址時，預檢會計入固定指示和實際格式。若在本機已知超限，就在讀頁、扣次及進入冷卻前提示縮短。若讀完網頁才超限，會停止後續生成，保留已受理的次數。
- **影片與文章。** 單獨的影片仍走影片功能。混合影片與文章時，即使只允許讀一頁，也會先請你分開問。行內 Markdown 依括號內的目的地判斷，標籤中的網址不會另算一篇。
- **引用被截斷。** 假如引用中第一篇的連結完整，第二篇只剩一半，要求讀第一篇時仍能選到它。即使兩篇間沒有空格，也不會把未完成的標籤或網址補成新目標。引用仍受原本的同頻及權限限制。
- **角色與設定草稿。** 舊角色檔若只剩 BOM 和空白，可在[設定精靈](../SETUP-PROMPT.md)預覽同一檔案的有效備份，確認後還原，或改填有效文字。終端機中 `.save` 驗證失敗時，按 Enter 繼續修改、`r` 重新輸入或 `q` 取消。空白備份仍不可套用。

沿用 v0.3.0 的[六指令與 80 欄](../OPERATOR-REFERENCE.md)、資料格式、權限與預設。`ask` 僅用 `public`，`public=False` 限本人，`public=True` 公開，省略依 `PUBLIC_DEFAULT`，出廠公開。私人回覆只限制 Discord 顯示，供應商仍可能收到內容。初次使用請採[限本人、低額度、進階功能關閉](../CONFIGURATION.md#daily)的設定。

## 安裝、更新及切回

1. 在 [v0.3.1 發行頁](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1)找齊六個附件及摘要。先比對 `SHA256SUMS` 本身的 SHA-256，再依清單比對所選檔案與頁面大小。缺檔或不符先停下。舊版使用[自己的指南](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.0/docs/WINDOWS-UPDATE.md)。
2. **全新目錄**按 [Windows 步驟 B](../WINDOWS-UPDATE.md#kit)解壓，在同層空白設定目錄執行 `py -3.12 -I -B ..\MenaKit\install.py new`。已自動初始化。若手動安裝 wheel 或 sdist，在新設定目錄驗證位置與版本後才執行一次 `init --apply`。
3. **已有資料**先停機、關閉自動重啟與精靈，私下完整備份。留在原工作目錄，用相同指令把 `new` 改為 `upgrade`，會新增 `.venv-0.3.1`。同版另裝用 `reinstall` 建立 `.venv-0.3.1-b`。保留舊環境與設定，不再初始化。用選定環境跑 `pip check` 和 `botmenagerie check`。
4. [切回](../WINDOWS-UPDATE.md#rollback)時先停機，改用原執行檔檢查同一份資料，保留最新 SQLite 帳本。獲准連線時只開一份，逐伺服器確認同步並重開表單，欄位不符先取消。

[本輪驗收紀錄](https://github.com/HaruLerrz/BotMenagerie/pull/27)採合成資料、離線 Discord SDK 和模擬傳輸。真人帳戶、實站取文、模型、帳單與部署均不在本次驗收範圍。v0.2.0 的真人紀錄只適用當時的測試。

<a id="english"></a>

## English release notes

[First installation](../QUICKSTART.en.md#2-install-in-an-empty-folder) · [Windows updates and rollback](../WINDOWS-UPDATE.md#english) · [Reproducible builds](README.md)

- **Access changes.** Requests and reports recheck the current server. If access is lost or the server instance disappears or changes, later sends and writes stop. Earlier transmissions and incurred usage remain.
- **Request size.** Explicit reads include fixed instructions and formatting in preflight. A request already known to exceed the limit stops before page retrieval, quota or cooldown. If the page itself puts an accepted request over the limit, generation stops and the accepted attempt still counts.
- **Links.** Videos alone use the video path. A mix of video and article links prompts separate questions before the page cap applies. The inline Markdown destination determines the target, even when the label looks like a URL.
- **Truncated quotes.** If the second link is cut off, a complete first link remains selectable, including when no space separates them. Incomplete labels and URLs do not become new targets. Existing channel and permission checks apply.
- **Recovery.** If an older persona file contains only a BOM and optional whitespace, preview and restore a valid backup for that file or enter valid text. In the terminal editor, after a failed `.save`, press Enter to keep editing, `r` to start over or `q` to cancel. Empty backups remain invalid.

v0.3.1 keeps v0.3.0 defaults, permissions and data formats. For `ask`, use `public=False` for private Discord display or `public=True` for a channel reply. Omission follows `PUBLIC_DEFAULT`, which ships as public. A provider may still receive private requests. Use an [owner-only trial](../CONFIGURATION.md#daily) with low limits and optional features off.

Verify `SHA256SUMS` against its own digest on the [version page](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1), then verify the selected download and its size. Stop on a mismatch. With an empty profile, run the kit’s `install.py new` from the sibling data folder. It initializes once. A fresh manual wheel or sdist install needs one `init --apply` after verification.

For an existing profile, stop all instances, disable automatic restarts and back up privately. Run `upgrade` in the original working directory to create `.venv-0.3.1` or `reinstall` for `.venv-0.3.1-b`. Keep the previous environment and skip initialization. Run `pip check` and `botmenagerie check` in the chosen environment. To roll back, stop first, validate the previous executable in the same folder and keep the latest SQLite data. After an authorized restart, check sync in every server and reopen the form. Cancel if fields differ.

[Verification](https://github.com/HaruLerrz/BotMenagerie/pull/27) uses synthetic data, the offline Discord SDK and simulated transports. No live Discord, provider, real page retrieval, billing or deployment verification is claimed for this version. The older live trial applied to v0.2.0 only.
