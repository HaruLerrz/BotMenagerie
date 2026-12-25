# Roadmap / 開發與驗收進度

**[版本與下載 / Releases](https://github.com/HaruLerrz/BotMenagerie/releases)** · [v0.3.2 更新重點](release-0.3.2/RELEASE.md) · [v0.2.0 發行回執](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) · [封存候選校驗](release-0.2.0/README.md) · [歷史紀錄](READINESS-2026-12-19.md)

> v0.3.2 的 `ask` 只認 `public`。私人選 `public=False`，公開選 `public=True`，省略依 `PUBLIC_DEFAULT`（出廠公開）。`private=True` 僅供辨認 v0.2.0。After any authorized switch or rollback, [check sync on each server](WINDOWS-UPDATE.md#sync), reopen the form and cancel on a mismatch.

勾選表示本列所述工作有證據。真實服務、平台與正式發布各自驗收。Checkmarks apply only to the scope named on each line.

## v0.3.2 / 功能與發行驗證

- [x] [#39](https://github.com/HaruLerrz/BotMenagerie/pull/39) 已整合搜尋、取文、影片引文、回覆保真、來源與權限隔離及送達確認。[六個指令與 77 欄設定](OPERATOR-REFERENCE.md)。
- [x] [#40](https://github.com/HaruLerrz/BotMenagerie/pull/40) 已合併影片正文 Markdown、混貼受理前拒絕與跨入口搜尋指引。
- [x] [#41](https://github.com/HaruLerrz/BotMenagerie/pull/41) 已更新影片選段指引，無可靠引文時要求省略整個選段區塊。模型的實際遵從情況仍待驗證。
- [建置與離線複驗](release-0.3.2/README.md) · [候選紀錄](https://github.com/HaruLerrz/BotMenagerie/pull/42)。合併與發行分別核准，正式版本以 [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) 為準。Release approval is separate from the source merge. Check the release listing for publication status.

## v0.3.1 / 修正與發行驗證

- [x] [#27 離線複驗](https://github.com/HaruLerrz/BotMenagerie/pull/27#issuecomment-7944254214)已確認授權複查、取文前的長度檢查、混合連結分流、截斷引用與角色復原。See the [patch notes](release-0.3.1/RELEASE.md#english) and [rebuild instructions](release-0.3.1/README.md).
- [發行與校驗紀錄](https://github.com/HaruLerrz/BotMenagerie/pull/27) · [Windows 並存更新與切回](WINDOWS-UPDATE.md#protect)。

## v0.3.0 / 離線驗收

- [x] [R4 #25](https://github.com/HaruLerrz/BotMenagerie/issues/25) 之 R4.3 [技術複驗已通過](https://github.com/HaruLerrz/BotMenagerie/pull/26#issuecomment-7932494268)。[六指令與 80 欄](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.0/docs/OPERATOR-REFERENCE.md) · [日常設定](CONFIGURATION.md#daily) · [v0.3.0 建置與驗證](release-0.3.0/README.md)。Offline technical review only. See [#26](https://github.com/HaruLerrz/BotMenagerie/pull/26) for the release checks.

## Through v0.2.0 / 截至 v0.2.0 的歷史紀錄

- [x] 公開原始碼、MIT、[繁中入門](GETTING-STARTED.zh-TW.md)與 [English quickstart](QUICKSTART.en.md)。Public repository and bilingual setup guides.
- [x] [當時的設定精靈](https://github.com/HaruLerrz/BotMenagerie/blob/v0.2.0/docs/SETUP-PROMPT.md)涵蓋 80 欄、伺服器權限、角色編輯、備份差異與回復。GUI in Traditional Chinese or English, plus terminal and CLI setup.
- [x] [13 個設定選項](PROVIDERS.md)、四類文字通訊方式與離線測試。Provider adapters, local text and spreadsheet extraction, optional media, JSON validation, search and bounded tools.
- [x] 身分、角色、頻道與討論串權限，短期記憶及[用量帳本](USAGE-ACCOUNTING.md)。Per-route access, bounded history and local accounting.
- [x] [公開網址讀取](PUBLIC-LINKS.md)預設關閉。Explicit reads across text adapters, limited automatic selection and earlier live evidence for one preset.
- [x] Windows 11 x64、Python 3.12 隔離新裝、兩個開發版升級、同版另裝及回復。Offline Discord SDK checks, simulated interruption, setup, local builds and dependency inventory.
- [x] v0.2.0 以既有測試帳戶完成一次私人回答、用量核對、Windows 停機與重連。One live text answer with persisted local counts after restart.
- [x] 完成 #24 合併比對、六個正式附件的匿名下載核對和發行後隔離安裝。See the [release receipt](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978).

## Still open / 尚待驗收

- [ ] 新帳戶首次使用、免費資格與最終帳單，真人 Discord 網址讀取及其他模型。New accounts, billing and live page reads remain open.
- [ ] [平台 #22](https://github.com/HaruLerrz/BotMenagerie/issues/22) · [供應商與用量 #23](https://github.com/HaruLerrz/BotMenagerie/issues/23)。Native platforms, container permissions, cloud hosts and provider-specific costs and limits.
- [ ] v0.3.1 真人 Discord、服務商與部署。Live service behavior and deployment remain unverified.

## Future work / 後續設計

Multiple active personas, a native file picker, additional native tools, schema enforcement, broader cancellation controls and hard spending limits remain separate proposals. 目前每個執行個體使用一份啟用中的角色設定。無須先開通所有供應商即可使用。
