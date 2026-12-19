# 八種 Discord AI Bot 的使用方式

[回到零基礎教學](GETTING-STARTED.zh-TW.md)

假設你在 Discord 問過一次「這週要讀什麼？」，隔天想接著問「那下週呢？」。機器人可能沿著回覆鏈讀取舊訊息、把上次對話存在自己的資料庫，或重啟後就忘了。選擇前，先決定**誰可以把哪些內容送給模型，以及你希望機器人記住多久**。

以下於 **2026-12-19** 依表中固定提交複核公開文件、設定範例、授權和相關原始碼。專案說明連到該版本 README，短碼連到 Git 提交。本篇比較文件，未安裝或實測第三方 Bot，沒有評分。帳號、模型費用、硬體和地區限制要按選用的功能另查。

| 你想做什麼 | 可先看 | 導入前先問 |
| --- | --- | --- |
| 在自己的電腦設定提問頻道與每人每日上限 | [BotMenagerie](#botmenagerie) | 重啟後不保留聊天脈絡，符合需求嗎？ |
| 從某一則訊息分出兩條對話 | [llmcord](#llmcord) | 這些被引用的訊息適合傳給模型嗎？ |
| 讓機器人查閱指定文件或呼叫工具 | [Dango](#dango) | 哪些檔案和資料來源可開放讀取？ |
| 在同一個伺服器經營多個角色 | [TomoriBot](#tomoribot) | 誰能新增、查看或移除個人與伺服器記憶？ |
| 結合聊天、點歌、遊戲和提醒 | [PigPig](#pigpig) | 哪些頻道需要長期保存與檢索對話？ |
| 切換模型後繼續先前的對話 | [chatGPT-discord-bot](#chatgpt-discord-bot) | 如何保護、備份和清理對話資料庫？ |
| 讓指定頻道的訊息自動觸發回覆 | [AIBot](#aibot) | 是否允許讀取其他公開頻道的訊息？ |
| 用桌面視窗管理本機模型 | [LLM-Discord-AI](#llm-discord-ai) | 電腦能否同時執行所選模型與 Bot？ |

## BotMenagerie

[專案說明](https://github.com/HaruLerrz/BotMenagerie/blob/3192b6daca93a7be9c1ac4d258e6481fe2aaaeea/README.md) · [3192b6da](https://github.com/HaruLerrz/BotMenagerie/commit/3192b6daca93a7be9c1ac4d258e6481fe2aaaeea) · [MIT](https://github.com/HaruLerrz/BotMenagerie/blob/3192b6daca93a7be9c1ac4d258e6481fe2aaaeea/LICENSE)

- **設定與使用**　以本機圖形精靈、終端選單或命令列設定名稱、角色提示詞、供應商、頻道與額度。可用斜線指令或提及 Bot 提問，並查詢用量。可選用 OpenAI 相容端點等多種模型介面。
- **記憶與資料**　依使用者、頻道與回覆可見性區分對話，短期脈絡會在程序重啟時消失。SQLite 另存提問計數與 [API 用量統計](https://github.com/HaruLerrz/BotMenagerie/blob/3192b6daca93a7be9c1ac4d258e6481fe2aaaeea/docs/USAGE-ACCOUNTING.md)，這些統計不包含對話本文。
- **執行環境**　[Python 3.11 以上](https://github.com/HaruLerrz/BotMenagerie/blob/3192b6daca93a7be9c1ac4d258e6481fe2aaaeea/pyproject.toml)，可在個人電腦執行，也有 Docker 部署路徑。本教學使用雲端模型，電腦要保持開機並可連網。

## llmcord

[專案說明](https://github.com/jakobdylanc/llmcord/blob/706d217ebc7e670889705ec648990989ed1516b7/README.md) · [706d217e](https://github.com/jakobdylanc/llmcord/commit/706d217ebc7e670889705ec648990989ed1516b7) · [MIT](https://github.com/jakobdylanc/llmcord/blob/706d217ebc7e670889705ec648990989ed1516b7/LICENSE.md)

- **設定與使用**　在 `config.yaml` 選供應商、模型和系統提示詞。可以從任一則回答分支討論，或用 `/model` 切換已設定的模型。具視覺能力的模型可處理圖片。
- **記憶與資料**　沿 Discord 回覆鏈取得脈絡，也能在討論串延續。歷史依賴 Discord 訊息，程式另有[容量受限的記憶體快取](https://github.com/jakobdylanc/llmcord/blob/706d217ebc7e670889705ec648990989ed1516b7/llmcord.py#L326-L333)，無須自建對話資料庫。
- **執行環境**　可用 Python 或 Docker Compose。支援 OpenRouter、OpenAI 等遠端服務，也能接 Ollama、LM Studio 或 vLLM。使用本機模型需另外準備模型服務。

## Dango

[專案說明](https://github.com/zhiro-labs/dango/blob/d6bf1d608818e7677eeeaa23d20eaafeb04a8d6c/README.md) · [d6bf1d60](https://github.com/zhiro-labs/dango/commit/d6bf1d608818e7677eeeaa23d20eaafeb04a8d6c) · [MIT](https://github.com/zhiro-labs/dango/blob/d6bf1d608818e7677eeeaa23d20eaafeb04a8d6c/LICENSE)

- **設定與使用**　網頁精靈可設定模型與角色，Discord 指令可管理對話。可用 Gemini、OpenAI、Claude 等服務或本機模型。選用[文件工作區及工具](https://github.com/zhiro-labs/dango/blob/d6bf1d608818e7677eeeaa23d20eaafeb04a8d6c/docs/features/tools.md)時，可接入檔案、HTTP API 或 SQL 查詢。
- **記憶與資料**　[按設定讀取近期頻道訊息](https://github.com/zhiro-labs/dango/blob/d6bf1d608818e7677eeeaa23d20eaafeb04a8d6c/dango/steps/fetch_history.py#L51-L77)。開啟工作區後，文件說明會由模型產生並儲存。建議準備專用目錄，只放允許分享的檔案。
- **執行環境**　提供 Docker Compose 與 Python／uv 路線。[Compose 範例](https://github.com/zhiro-labs/dango/blob/d6bf1d608818e7677eeeaa23d20eaafeb04a8d6c/docker-compose.yml)將設定資料掛載到主機，網頁介面可控制容器且沒有登入畫面，請維持本機存取。

## TomoriBot

[專案說明](https://github.com/Bredrumb/TomoriBot/blob/ffb3846cc80739fb011a4e331eb13896e1eb7e2b/README.md) · [ffb3846c](https://github.com/Bredrumb/TomoriBot/commit/ffb3846cc80739fb011a4e331eb13896e1eb7e2b) · [AGPL-3.0-only](https://github.com/Bredrumb/TomoriBot/blob/ffb3846cc80739fb011a4e331eb13896e1eb7e2b/package.json) · [授權全文](https://github.com/Bredrumb/TomoriBot/blob/ffb3846cc80739fb011a4e331eb13896e1eb7e2b/LICENSE)

- **設定與使用**　在 Discord 透過 `/setup`、`/providers` 和 `/persona` 管理雲端或本機模型、多個角色與外觀。另有成員歡迎、提醒、語音與擲骰等功能。
- **記憶與資料**　[長期記憶](https://github.com/Bredrumb/TomoriBot/blob/ffb3846cc80739fb011a4e331eb13896e1eb7e2b/docs/zh-TW/features/knowledge/memory/long-term-memory.md)可保存跨重啟的事實，分個人與伺服器管理。個人記憶可能跨伺服器使用，管理員可調整自動儲存權限。
- **執行環境**　提供 Bun 設定精靈與 Docker Compose 路線，使用 [PostgreSQL](https://github.com/Bredrumb/TomoriBot/blob/ffb3846cc80739fb011a4e331eb13896e1eb7e2b/docker-compose.yaml)。本機推論或 ComfyUI 圖像流程須另外準備對應服務及運算資源。

## PigPig

[專案說明](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/blob/1e7663913d4ed7cda800817b9a877b5c27161f20/README.md) · [1e766391](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/commit/1e7663913d4ed7cda800817b9a877b5c27161f20) · [MIT](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/blob/1e7663913d4ed7cda800817b9a877b5c27161f20/LICENSE)

- **設定與使用**　可用本機多模態模型或 OpenAI、Anthropic、Gemini。透過設定檔、Discord 指令與[網頁管理介面](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/blob/1e7663913d4ed7cda800817b9a877b5c27161f20/dashboard/main.py)管理不同功能。角色提示詞可依伺服器與頻道調整。另有點歌、提醒和[問答、接龍等遊戲](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/blob/1e7663913d4ed7cda800817b9a877b5c27161f20/cogs/games.py)。
- **記憶與資料**　[長期記憶系統](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/blob/1e7663913d4ed7cda800817b9a877b5c27161f20/docs/cogs/memory/index.md)會處理並索引適用頻道的對話，可用語意搜尋取回。部署前檢查[記憶開關](https://github.com/zi-yue-1129/ai-discord-bot-PigPig/blob/1e7663913d4ed7cda800817b9a877b5c27161f20/base_configs/memory.yaml)與向量資料庫位置，實際保留期限未查證。
- **執行環境**　Python 3.11 以上，播放音樂需 FFmpeg。依功能另評估 Qdrant 與本機模型的 GPU 資源。

## chatGPT-discord-bot

[專案說明](https://github.com/Zero6992/chatGPT-discord-bot/blob/213347d41e4727f9c2c002c768f2b06d345fc839/README.md) · [213347d4](https://github.com/Zero6992/chatGPT-discord-bot/commit/213347d41e4727f9c2c002c768f2b06d345fc839) · [GPL-2.0-only](https://github.com/Zero6992/chatGPT-discord-bot/blob/213347d41e4727f9c2c002c768f2b06d345fc839/pyproject.toml) · [授權全文](https://github.com/Zero6992/chatGPT-discord-bot/blob/213347d41e4727f9c2c002c768f2b06d345fc839/LICENSE)

- **設定與使用**　用 `.env` 和 `config.toml` 管理憑證、模型別名與權限。支援多家雲端 API 和本機相容服務。可用 `/provider`、`/switchpersona` 切換模型與角色，另有圖片搜尋與影音生成指令。
- **記憶與資料**　[對話預設儲存在 SQLite](https://github.com/Zero6992/chatGPT-discord-bot/blob/213347d41e4727f9c2c002c768f2b06d345fc839/README.md#L192-L219)，可跨重啟延續，依使用者及對話位置等條件分開。此版預設保留 100 輪完成的對話，閒置 30 天後到期，管理員可調整。
- **執行環境**　Python 3.12–3.14 或 Docker Compose。選用本機模型需執行對應模型服務。透過其他工具的帳戶登入另有環境與授權限制。

## AIBot

[專案說明](https://github.com/RealmsNetwork/AIBot/blob/5fc6b5d012bc26ae9f615c3ab2c3a7a5c04fdc1e/README.md) · [5fc6b5d0](https://github.com/RealmsNetwork/AIBot/commit/5fc6b5d012bc26ae9f615c3ab2c3a7a5c04fdc1e) · **授權標示有差異，待維護者釐清**

- **設定與使用**　用 `.env` 與 `config.json` 設定頻道、供應商及系統提示詞。可設定一般聊天及趣味吐槽頻道，收到符合條件的訊息便自行回覆。可接 OpenAI、Gemini、Anthropic、Ollama 等服務。
- **記憶與資料**　直接取用 Discord 近期訊息。此版[設定範例](https://github.com/RealmsNetwork/AIBot/blob/5fc6b5d012bc26ae9f615c3ab2c3a7a5c04fdc1e/config.json)也開啟其他公開頻道取樣。導入前先查明成員可接受的讀取範圍。
- **執行環境**　Node.js 22 以上或 Docker Compose。另有可選的 Python 運算工具。
- **授權核對**　同一提交的 [README 授權段落](https://github.com/RealmsNetwork/AIBot/blob/5fc6b5d012bc26ae9f615c3ab2c3a7a5c04fdc1e/README.md#L149-L151)和 [package.json](https://github.com/RealmsNetwork/AIBot/blob/5fc6b5d012bc26ae9f615c3ab2c3a7a5c04fdc1e/package.json)寫 MIT，但 [LICENSE](https://github.com/RealmsNetwork/AIBot/blob/5fc6b5d012bc26ae9f615c3ab2c3a7a5c04fdc1e/LICENSE) 收錄 GPL 第 3 版。若要修改或散布，請先向維護者確認適用條款。

## LLM-Discord-AI

[專案說明](https://github.com/Ebstral/LLM-Discord-AI/blob/62a19360e2578aa693e8e29d827b04ec2d82bace/README.md) · [62a19360](https://github.com/Ebstral/LLM-Discord-AI/commit/62a19360e2578aa693e8e29d827b04ec2d82bace) · [MIT](https://github.com/Ebstral/LLM-Discord-AI/blob/62a19360e2578aa693e8e29d827b04ec2d82bace/LICENSE)

- **設定與使用**　用 `config.json` 設定系統提示詞與模型服務，再從[桌面視窗](https://github.com/Ebstral/LLM-Discord-AI/blob/62a19360e2578aa693e8e29d827b04ec2d82bace/GUI.py)管理聊天、重設記憶並查看資源用量。支援 Ollama、LM Studio 和圖片輸入。
- **記憶與資料**　[對話程式](https://github.com/Ebstral/LLM-Discord-AI/blob/62a19360e2578aa693e8e29d827b04ec2d82bace/nebot.py#L186-L236)依使用者保留記憶體中的訊息，文字與圖片脈絡可分別限制。其他日誌的保留方式未查證。
- **執行環境**　Python 搭配本機模型服務，需依所選模型確認記憶體和顯示卡需求。即使採本機推論，Discord 訊息仍透過 Discord 傳送。

## 把選擇落實到測試伺服器

先用無個資的測試資料，在兩個不同頻道各提一個問題。再試一次回覆舊訊息、變更角色、重新啟動，記錄哪些資料仍然可見。分別確認 Discord、Bot 主機和模型供應商的資料保留方式。清除其中一處的記憶，不代表其他地方也會刪除資料。

這裡只列查到的功能。沒有列出的社群工具、最低硬體需求與其他資料留存行為均未查證。上述授權標示只涵蓋專案本身，使用第三方模型或服務仍要另查條款。

[開始用 BotMenagerie 完成第一則回覆](GETTING-STARTED.zh-TW.md)
