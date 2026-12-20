# Roadmap / 開發與驗收進度

**0.2.0 正式版候選，尚未發布 / Unpublished release candidate** · [本輪驗收 / Review](release-0.2.0/README.md) · [歷史紀錄](READINESS-2026-12-19.md)

勾選表示本列所述工作有證據。真實服務、平台與正式發布各自驗收。Checkmarks apply only to the scope named on each line.

## Candidate scope / 已納入候選

- [x] 公開原始碼、MIT、[繁中入門](GETTING-STARTED.zh-TW.md)與 [English quickstart](QUICKSTART.en.md)。Public repository and bilingual setup guides.
- [x] [設定精靈](SETUP-PROMPT.md)涵蓋 80 欄、伺服器權限、角色編輯、備份差異與回復。GUI in Traditional Chinese or English, plus terminal and CLI setup.
- [x] [13 個設定選項](PROVIDERS.md)、四類文字通訊方式與離線測試。Provider adapters, local text and spreadsheet extraction, optional media, JSON validation, search and bounded tools.
- [x] 身分、角色、頻道與討論串權限，短期記憶及[用量帳本](USAGE-ACCOUNTING.md)。Per-route access, bounded history and local accounting.
- [x] [公開網址讀取](PUBLIC-LINKS.md)預設關閉。Explicit reads across text adapters, limited automatic selection and earlier live evidence for one preset.
- [x] Windows 11 x64、Python 3.12 隔離新裝、兩個開發版升級、同版另裝及回復。Offline Discord SDK checks, simulated interruption, setup, local builds and dependency inventory.

## Still open / 尚待驗收

- [ ] 經核准的[真人驗收](release-0.2.0/README.md#human)涵蓋首次私人回覆、網址與 Windows 生成後退出。Live delivery and restart.
- [ ] [平台 #22](https://github.com/HaruLerrz/BotMenagerie/issues/22) · [供應商與用量 #23](https://github.com/HaruLerrz/BotMenagerie/issues/23)。Native platforms, container permissions, cloud hosts and provider-specific costs and limits.
- [ ] 獨立複驗、真人核准、合併比對、正式發行與匿名下載複測。See the [release plan](release-0.2.0/RELEASE.md).

## Future work / 後續設計

Multiple active personas, a native file picker, additional native tools, schema enforcement, broader cancellation controls and hard spending limits remain separate proposals. 目前每個執行個體使用一份啟用中的角色設定。無須先開通所有供應商即可使用預覽版。
