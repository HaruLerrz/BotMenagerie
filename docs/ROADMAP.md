# Roadmap / 開發與驗收進度

**[v0.2.0 已發布 / Released](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.2.0)** · [R3 發行回執](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) · [封存候選校驗](release-0.2.0/README.md) · [歷史紀錄](READINESS-2026-12-19.md)

> 第一次私人文字回答依安裝來源選擇。正式 Windows ZIP 及固定來源 `82532fe` 選 `private=True`。R4 原始碼選 `public=False`。Check [version and per-server sync](WINDOWS-UPDATE.md#sync) before sending.

勾選表示本列所述工作有證據。真實服務、平台與正式發布各自驗收。Checkmarks apply only to the scope named on each line.

## Released scope / 已發行

- [x] 公開原始碼、MIT、[繁中入門](GETTING-STARTED.zh-TW.md)與 [English quickstart](QUICKSTART.en.md)。Public repository and bilingual setup guides.
- [x] [設定精靈](SETUP-PROMPT.md)涵蓋 80 欄、伺服器權限、角色編輯、備份差異與回復。GUI in Traditional Chinese or English, plus terminal and CLI setup.
- [x] [13 個設定選項](PROVIDERS.md)、四類文字通訊方式與離線測試。Provider adapters, local text and spreadsheet extraction, optional media, JSON validation, search and bounded tools.
- [x] 身分、角色、頻道與討論串權限，短期記憶及[用量帳本](USAGE-ACCOUNTING.md)。Per-route access, bounded history and local accounting.
- [x] [公開網址讀取](PUBLIC-LINKS.md)預設關閉。Explicit reads across text adapters, limited automatic selection and earlier live evidence for one preset.
- [x] Windows 11 x64、Python 3.12 隔離新裝、兩個開發版升級、同版另裝及回復。Offline Discord SDK checks, simulated interruption, setup, local builds and dependency inventory.
- [x] 正式版以既有測試帳戶完成一次私人回答、用量核對、Windows 停機與重連。One live text answer with persisted local counts after restart.
- [x] 完成 #24 合併比對、六個正式附件的匿名下載核對和發行後隔離安裝。See the [release receipt](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978).

## Still open / 尚待驗收

- [ ] 新帳戶首次使用、免費資格與最終帳單，真人 Discord 網址讀取及其他模型。New accounts, billing and live page reads remain open.
- [ ] [平台 #22](https://github.com/HaruLerrz/BotMenagerie/issues/22) · [供應商與用量 #23](https://github.com/HaruLerrz/BotMenagerie/issues/23)。Native platforms, container permissions, cloud hosts and provider-specific costs and limits.
- [ ] [R4 #25](https://github.com/HaruLerrz/BotMenagerie/issues/25) 由獨立監工複驗。[操作對照](OPERATOR-REFERENCE.md)與[日常設定](CONFIGURATION.md#daily)隨原始碼送審。R4 is an offline development change. No new release or deployment.

## Future work / 後續設計

Multiple active personas, a native file picker, additional native tools, schema enforcement, broader cancellation controls and hard spending limits remain separate proposals. 目前每個執行個體使用一份啟用中的角色設定。無須先開通所有供應商即可使用。
