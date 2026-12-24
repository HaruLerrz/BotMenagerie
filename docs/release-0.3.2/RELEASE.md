# BotMenagerie v0.3.2 候選版 / Release candidate

[English](#english) · [重建、校驗及更新 / Build, verify and update](README.md) · [v0.3.1](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1)

**這份說明隨尚未發布的 v0.3.2 候選版提供。** 此時 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 的 Latest 仍是 v0.3.1。一般使用者請依 [v0.3.1 安裝指南](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md) 操作。候選版只用核對過的本機附件和合成資料離線驗證。

## 這版改了什麼

1. **搜尋**　`web=auto` 不再因問題中的用字直接搜尋。一般文字對話只有在支援的互動模式下，模型有效要求搜尋且仍有權限，才會另送搜尋請求。首輪提供自動搜尋工具時，會提示模型先利用已有對話、常識和可用的本機工具。同一人在同一伺服器和頻道的公開普通對話開啟記憶後，可從斜線指令接續到提及，反向也可以。私人對話分開儲存。模型仍可能選錯。需要搜尋時選 `web=on`，要關閉搜尋選 `web=off`。這個開關不控制網址取文和影片功能。[搜尋與用量](../USAGE-ACCOUNTING.md)
2. **網頁取文**　[公開 HTTPS 取文](../PUBLIC-LINKS.md) 預設關閉。開啟後，`ask` 的 `read_links=true` 只讀本次問題中的目標。程式依 HTTP 回應、頁面結構和同頁的存取聲明核對正文。無法確認公開時停止取文。明示取文若沒有可用正文，就不送模型。斜線指令、提及及合格回覆若同時貼入 YouTube 和一般網頁的實際目的地，即使未勾選取文、關閉取文或變更搜尋模式，也會在受理前拒絕。請分開提問。拒絕時不讀頁、不上傳、不生成、不扣額，也不增加冷卻或歷史。取文也請與附件、JSON 和強制搜尋分開。
3. **影片原文時間碼**　[YouTube 回覆](../YOUTUBE.md) 分別標示授權逐字稿、說明欄和未核實的模型文字。影片正文使用一般 Markdown，保留清單、程式區塊及原有引文。首頁列出逐片來源狀態，每頁標示模型回答未核實。回覆新舊影片訊息時，經授權只引用該頁正文。模型或管理員選定的原句即使沒有數字，也能連到同片原文的起點。程式核對片源、原文、唯一位置、順序和時間，未選段或核對失敗就不建立跳轉。選段與回答共用一次生成，不增加模型請求。請自行核對上下文和更正。
   - [#41](https://github.com/HaruLerrz/BotMenagerie/pull/41) 更新了選段指引。只有模型掌握原始逐字稿，能直接、可靠地引證時，才在回答末尾附上 `video-quotes` 區塊。缺少依據、內容無關或不確定時，指引要求省略整個區塊。模型仍可能輸出一般 JSON。程式會保留正文中的 `{}` 與程式碼範例。
4. **回覆保真**　普通回答保留重複字句、標點、表情符號和換行。舊的自動清理設定可留在檔案裡，程式會忽略。仍可[選用繁中轉換和指定詞語](../CONFIGURATION.md)。Discord 表格排版和分段不改寫記憶。
5. **資料來源與權限**　附件（含文字與 XLSX）、引用、取文及影片只用於本輪，不讀寫一般聊天記憶，也不開放本機工具。需要追問時請重新提供素材。實際搜尋請求不帶先前對話、草稿或受歷史影響的工具結果，搜尋回合不寫回記憶。處理期間會再檢查權限，偵測到撤權便停止後續操作。已送出的內容可能仍可見。
6. **送達確認**　普通對話若仍可能改用搜尋或本機工具，會暫留文字草稿。無工具時仍可預覽。啟用記憶時，符合條件的問答須等 Discord 成功接收最終回覆、附件及所有分頁才寫入。若中途失敗或撤權，下一輪不會引用未送完的問答。已受理的提問仍計次，實際費用請查供應商。

[六個指令](../OPERATOR-REFERENCE.md) 保持不變，精靈設定從 80 欄減為 77 欄。停用的 `PROSE_CLEANUP_ENABLED`、`COLLAPSE_EMOJI_JSON`、`REMOVE_EMOJI_JSON` 只保留既有 `.env` 行，不必補填。切回 v0.3.1 會重新讀取這些值，請先檢查。角色及其餘欄位預設值保持不變。`ask` 的 `public=False` 限本人，`public=True` 傳到頻道，省略時依 `PUBLIC_DEFAULT`，出廠公開。私人顯示仍可能將內容送給供應商。直接提及和訊息回覆會公開。

[首次成功後](../GETTING-STARTED.zh-TW.md#next)可按[提問實例](../CONFIGURATION.md#ask-zh)設定搜尋、取文、附件、影片與 JSON，並核對冷卻與用量。

## 安裝與切回

- [離線候選驗證](README.md#source) 使用固定候選提交和同批校驗值。**正式發布後**才從該版發行頁取得正式附件及校驗值。套件版號相同也要核對來源。
- [全新安裝或更新](README.md#install) 請選一種方式。Windows ZIP 的 `new` 會初始化空目錄。從 v0.3.1 更新，先停機、關閉精靈和自動重啟，私下完整備份，保留舊環境。在原設定目錄用 `upgrade` 建立並存環境，不再初始化。
- [切回 v0.3.1](README.md#rollback) 時先停機，在同一目錄改用舊執行檔，保留最新 SQLite 帳本。正式換版或切回後，獲准連線時逐伺服器核對指令同步，重開表單，欄位不符請取消。

本版的驗證範圍限於本機與模擬傳輸。真人模型能否遵從搜尋及選段指引、Discord 實際畫面、網站回應、帳單與部署均未驗證。

<a id="english"></a>

## English

**These notes accompany an unpublished v0.3.2 candidate.** At this stage [v0.3.1](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1) remains Latest. For normal use, follow [its installation guide](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/WINDOWS-UPDATE.md#english). Use verified local candidate files and synthetic data for offline checks only.

### Changes

1. **Search.** With `web=auto`, wording alone no longer starts a search. In an eligible interactive chat, a valid model tool request can add a search call while permission still holds. When automatic search is available, the first request asks the model to use the supplied conversation, general knowledge and local tools when sufficient. With memory enabled, ordinary public chat can continue between slash commands and mentions for the same user, server and channel. Private history stays separate. The model may still choose incorrectly. Use `web=on` to request search or `web=off` to disable it. Page reading and video processing have separate controls. [Usage accounting](../USAGE-ACCOUNTING.md)
2. **Page reading.** [Public HTTPS reading](../PUBLIC-LINKS.md) defaults to off. When enabled, `read_links=true` in `ask` uses only targets in the current question. HTTP responses, page structure and access declarations for that page determine whether the body is available. The reader stops when public access is unclear. An explicit read without usable text makes no model request. Ask about YouTube videos and ordinary pages separately. Slash commands, mentions and eligible replies reject mixed destinations before admission, even with reading disabled or in a different search mode. Rejection causes no page reads, uploads, generation, quota use, cooldown or history entry. Keep page reads separate from attachments, JSON and forced search.
3. **Video quotations.** [YouTube replies](../YOUTUBE.md#english-guide) distinguish authorised transcripts, descriptions and unverified model prose. The answer uses ordinary Markdown with lists, code blocks and genuine quotations intact. The first page lists source status for each video. Each page marks the answer as unverified. Authorised replies to either message format quote only that page’s answer. A model or operator can select a line with no numbers. Links point to the original cue after checks of the video ID, exact wording, unique position, order and timing. Missing or invalid selections produce no jumps. Selection uses the same generation without another model call. Review context and corrections yourself.
   - [#41](https://github.com/HaruLerrz/BotMenagerie/pull/41) updates the quotation guidance. The model should append a final `video-quotes` block only when it has the original transcript and can quote directly relevant, reliable evidence. Otherwise it should omit the entire block. The model may still produce ordinary JSON. Literal `{}` and code examples in the answer are preserved.
4. **Reply fidelity.** Ordinary replies preserve repeated words, punctuation, emoji and line breaks. Retired cleanup settings are ignored and can remain in the profile. Optional [Traditional Chinese conversion and term preferences](../CONFIGURATION.md) remain available. Discord table layout and pagination do not change history.
5. **Sources and permissions.** Attachments including text and XLSX, quotes, page reads and videos use no ordinary chat history or local tools and leave no turn in memory. Supply the material again for follow-ups. Actual search requests omit prior chat, drafts and tool results influenced by history and the search turn stays out of history. Permission checks stop further work after detected revocation. Previously sent content may remain visible.
6. **Delivery.** Chat drafts are held while the model can still switch to search or a local tool. Tool-free replies can still preview. With history enabled, eligible turns are saved only after Discord accepts the final reply, attachments and every page. Partial delivery, failure or revoked access leaves the unfinished exchange out of the next turn. Admitted attempts still count. Check charges with the provider.

The [six commands](../OPERATOR-REFERENCE.md) are unchanged. The wizard now has 77 settings, down from 80. Leave existing `PROSE_CLEANUP_ENABLED`, `COLLAPSE_EMOJI_JSON` and `REMOVE_EMOJI_JSON` lines in `.env` without adding missing ones. Review them before reverting because v0.3.1 reads them again. The persona and defaults for retained settings are unchanged. In `ask`, choose `public=False` for private Discord display or `public=True` for the channel. Omission follows `PUBLIC_DEFAULT` (factory public). Providers may still receive private input. Mentions and message replies are public.

[After the first reply](../QUICKSTART.en.md#next), use the [examples](../CONFIGURATION.md#ask-en) to select search, pages, files, videos or JSON and check cooldowns and usage.

### Installation and rollback

- For [offline verification](README.md#source), pin the candidate commit and its own hashes. Only after publication should you use the official files and checksums on the corresponding release page. Verify the source even when the version number matches.
- [Choose one installation method](README.md#install). The Windows kit's `new` initializes an empty profile. To update v0.3.1, stop the bot, editor and automatic restarts. Make a private backup and keep the old environment. Run `upgrade` from the original profile to install alongside it. Skip initialization.
- To [return to v0.3.1](README.md#rollback), stop first and use the old executable in the same folder with the latest SQLite data. After an authorised switch in either direction, check command sync in each server, reopen the form and cancel if the options differ.

Verification is limited to offline and simulated operation. Model compliance with search and quotation guidance, live Discord rendering, website responses, billing and deployment remain unverified.
