# Roadmap / 開發與驗收進度

**0.2.0.dev12 · Public Preview** · [驗收矩陣、版本與待辦 / Evidence and next checks](READINESS-2026-12-19.md)

勾選表示本列所述工作有證據。真實服務、平台與正式發布各自驗收。Checkmarks apply only to the scope named on each line.

## Available in the preview / 已納入預覽

- [x] 公開原始碼、MIT、[繁中入門](GETTING-STARTED.zh-TW.md)與 [English quickstart](QUICKSTART.en.md)。Public repository and bilingual setup guides.
- [x] [設定精靈](SETUP-PROMPT.md)涵蓋 80 欄、伺服器權限、角色編輯、備份差異與回復。GUI in Traditional Chinese or English, plus terminal and CLI setup.
- [x] [13 個設定選項](PROVIDERS.md)、四類文字通訊方式與離線測試。Provider adapters, local text and spreadsheet extraction, optional media, JSON validation, search and bounded tools.
- [x] 身分、角色、頻道與討論串權限，短期記憶及[用量帳本](USAGE-ACCOUNTING.md)。Per-route access, bounded history and local accounting.
- [x] [公開網址讀取](PUBLIC-LINKS.md)預設關閉。Explicit reads across text adapters, limited automatic selection and earlier live evidence for one preset.
- [x] Windows 隔離回歸、安裝、OpenCC、本機 SDK 指令註冊及模擬中斷。Offline verification, package and dependency inventory, advisory and privacy review for the dated snapshot.

## Still open / 尚待驗收

- [ ] 一組經核准的[真人驗收](READINESS-2026-12-19.md#owner-uat)涵蓋首次回覆、網址與 Windows 生成後退出。Live first response, link delivery and restart.
- [ ] 其他平台、容器權限與實際服務相容性。macOS, current Linux, ARM64, Docker, cloud hosts and provider-specific costs and limits.
- [ ] 正式候選重新核對授權、隱私、封裝與支援範圍，取得正式發布核准。Stable release requires a separate decision.

## Future work / 後續設計

Multiple active personas, a native file picker, additional native tools, schema enforcement, broader cancellation controls and hard spending limits remain separate proposals. 目前每個執行個體使用一份啟用中的角色設定。無須先開通所有供應商即可使用預覽版。
