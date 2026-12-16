# Role settings / 角色設定編輯（開發候選）

BotMenagerie 的共用精靈目前提供 GUI、TUI、CLI 三種模式，以及角色設定的安全本機儲存。所有選用動作都必須明確確認；設定精靈不啟動 Discord Bot、不呼叫 AI API，也不自動部署。

## Local configuration / 本機設定

從專案目錄與獨立 Python 3.11+ 虛擬環境使用：

```sh
python -m botmenagerie.setup_wizard tui
python -m botmenagerie.setup_wizard gui
python -m botmenagerie.setup_wizard list
python -m botmenagerie.setup_wizard check
# Read the complete prompt from stdin, avoiding shell argument history:
python -m botmenagerie.setup_wizard prompt-draft --apply --activate < private-persona.txt
```

`prompt-draft --apply` 只在忽略追蹤的 `.env.private/` 寫入新的 UTF-8 私人草稿，保留原本 `persona.txt` 與設定。加上 `--activate` 才會將 `PROMPT_FILE` 指向新草稿，並驗證後寫入 `.env`；TUI／GUI 提供選用確認，再由一般 Save 操作提交設定。尚未儲存的編輯不影響服務。

Saved private files use restrictive POSIX permissions (0700 for the directory and 0600 for new files). The file is ignored by Git and the Docker build context. Do not paste secrets into command-line arguments or commit local prompts to a public repository.

## Docker / 無桌面 VPS

預設 Compose 使用既有 `persona.txt`，無須額外角色檔案。只有明確選用 `.env.private/persona-*.txt` 後，需要**明確選擇**唯讀目錄掛載，並檢查 Docker container UID 10001 是否具有遍歷資料夾及讀取該檔案的權限。精靈採 0700／0600，Linux 宿主通常需另外設定精確的 ACL 或安全所有權。請勿用 chmod 777 或 world-readable 權限處理私人 Prompt。

```sh
docker compose -f compose.yaml -f compose.prompt.yaml config
# Only after deployment authorization and permission verification:
docker compose -f compose.yaml -f compose.prompt.yaml up -d --build
```

`compose.prompt.yaml` 只加入 `/app/.env.private` 唯讀 bind mount，拒絕自動建立不存在的宿主來源目錄；不開啟新連接埠。SSH VPS 可完整使用 TUI／CLI，不需要安裝圖形桌面或對外開放 GUI 服務。

On Windows/macOS, permissions and Docker Desktop mapping need platform-specific acceptance. Local creation and .env save are separate file operations; a failed .env save may leave an unselected but private draft. No automatic restart, remote SSH deployment, paid provider call, or production migration occurs.

**Status:** developmental implementation. Full Windows GUI, headless VPS, Docker UID/mount and safe public-release acceptance are pending.
