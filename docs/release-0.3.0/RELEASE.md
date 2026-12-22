# BotMenagerie v0.3.0

[繁中入門](../GETTING-STARTED.zh-TW.md#install) · [English](#english) · [Windows 校驗、更新與切回](../WINDOWS-UPDATE.md) · [重建與驗證](README.md)

## 下載前先看版本

在 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 中找到 [v0.3.0 專頁](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.0)。該頁列出完整提交、指定來源 ZIP 的 SHA-256、根清單摘要，以及六份附件的大小與 SHA-256。若仍未列出或不齊全，請保留原環境。使用上一版時請查[該版指南](https://github.com/HaruLerrz/BotMenagerie/blob/v0.2.0/docs/WINDOWS-UPDATE.md)。

- **回答可見範圍。** `ask` 只認 `public`，私人選 `public=False`，公開選 `public=True`。省略時依 `PUBLIC_DEFAULT`，出廠公開。舊 `private=True` 僅供辨認 v0.2.0。私人只限制 Discord 顯示，供應商仍可能收到內容。
- **Discord 操作。** [六指令和 80 欄](../OPERATOR-REFERENCE.md)列出實際參數、出廠預設與用途。權限檢查涵蓋頻道、討論串與引用。影片與文章混問時先提示拆開，行內連結依目的地判斷。
- **設定與回復。** [精靈](../SETUP-PROMPT.md)共用欄位驗證，支援雙語 GUI、英文 TUI 與 CLI，可預覽正式角色、核對設定差異與復原備份。
- **第一次提問前。** 先按[首次試跑欄](../CONFIGURATION.md#daily)限制本人與私人頻道，個人和全服務各 3 次，關閉進階功能。選 `public=False` 和 `web=off`，不附檔。日常按需逐項調整。

下載 `SHA256SUMS` 和所選套件，先比對清單本身與專頁，再核對套件。Windows ZIP 解壓後從同層設定目錄執行 `py -3.12 -I -B ..\MenaKit\install.py new`。手動安裝 wheel 或 sdist 才需在全新設定目錄執行一次 `init --apply`。

已有設定時先停機，完整備份。從原目錄用 `upgrade` 在旁安裝，或用 `reinstall` 安裝第二份 0.3.0。不再初始化。切回時停機，保留最新 SQLite，在原目錄用原環境的 `check` 驗證。獲准連線後只啟動一份，換版或切回都要[逐伺服器核對同步](../WINDOWS-UPDATE.md#sync)，重開表單。若欄位不符，先取消。

本版採合成資料、離線 Discord SDK 與模擬傳輸。參閱 [R4.3 技術複驗](https://github.com/HaruLerrz/BotMenagerie/pull/26#issuecomment-7932494268)和 [#26 發行驗收](https://github.com/HaruLerrz/BotMenagerie/pull/26)。[上次真人測試](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978)限 v0.2.0。未涵蓋本版真人服務、真實取文、跨版本試跑、計費或部署。

<a id="english"></a>

## English

[Quickstart](../QUICKSTART.en.md) · [Windows installation and rollback](../WINDOWS-UPDATE.md#english) · [Build instructions](README.md)

Find [v0.3.0](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.0) in [published releases](https://github.com/HaruLerrz/BotMenagerie/releases). Use its full commit, commit ZIP hash, manifest hash, asset sizes and checksums. If incomplete, keep your current installation. Verify `SHA256SUMS` against the page first, then check your chosen file.

- **Visibility changed.** `ask` accepts only `public`. Choose `public=False` for a private Discord reply or `public=True` for a channel reply. Omission follows `PUBLIC_DEFAULT` (factory public). `private=True` identifies v0.2.0 only. Providers may still receive private input.
- **Discord and setup.** See [six commands and 80 fields](../OPERATOR-REFERENCE.md). Route checks cover channels, threads and reply context. Inline links use destinations. Mixed video and article questions prompt a split. The bilingual desktop and English terminal editors share validation, persona preview and backup recovery.
- **First trial.** Restrict the route to the owner in one private channel. Use three attempts each for user and service, advanced features off, `public=False` and `web=off`. Choose [daily options](../CONFIGURATION.md#daily) separately.

For a fresh profile, use Windows `install.py new` or manually install the wheel or sdist and initialize once. For an existing profile, stop and back up first. Use `upgrade` or `reinstall` in the original folder without initializing. To switch back, stop and check the previous executable, keeping the newest SQLite data. On any authorized switch or rollback, run only one instance, verify sync per server and reopen the form. Cancel on any mismatch.

[Verification](https://github.com/HaruLerrz/BotMenagerie/pull/26) uses synthetic data, the offline Discord SDK and simulated transports. Live account evidence was for v0.2.0. No live services, real page retrieval, cross-version trial, billing or deployment verification for v0.3.0.
