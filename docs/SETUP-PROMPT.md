# Setup wizard and current Prompt / 共用設定精靈與角色設定

BotMenagerie uses a common local editor for the desktop GUI, terminal TUI and scriptable CLI. This checkout covers [77 shared settings](OPERATOR-REFERENCE.md) with local validation and 13 provider choices. See [trial and daily values](CONFIGURATION.md#daily). Editing settings does not start the bot or contact a model.

**從原設定目錄開啟 / Open from your profile folder**　[首次安裝](GETTING-STARTED.zh-TW.md#install) · [First install](QUICKSTART.en.md#2-install-in-an-empty-folder) · [更新、重裝與切回 / Update and rollback](WINDOWS-UPDATE.md)。

[v0.3.2 候選校驗 / Candidate checks](release-0.3.2/RELEASE.md) · [Windows ZIP](WINDOWS-UPDATE.md#kit) · [Verify the download](WINDOWS-UPDATE.md#kit-en). Use the same virtual environment for GUI and TUI. After `install.py new`, skip `init`. An existing profile never needs initialization.

若要修復舊版誤存的空白 BOM 角色檔，先保留原檔與備份，再按[角色復原說明](#bom-recovery)操作。切回舊版前先用目前的精靈確認角色內容有效。

Windows 依教學安裝後，每次只開一個編輯器。以下三行分別開啟視窗、打開英文終端選單、列出 77 個欄位的設定狀態。請選一行。重裝至第二個環境時改用 `.venv-0.3.2-b`。

```powershell
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard gui
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard tui
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard list
```

If Tk is unavailable, run the second command. The package registers one console command, `botmenagerie`. The wizard is a Python module. In the examples below substitute the Python and console executables from your active environment. Use `init --apply` only when creating a new profile. Stop the service before a restore and run `check` before restarting.

<a id="operate"></a>
## 從哪裡改設定 / Choose an editor

| 目的 / Task | 操作 / Action |
| --- | --- |
| 視窗 / GUI | 先檢查語言、伺服器與模型，驗證後按「儲存」。角色文字另用「儲存並備份」。Check language, servers and model, validate and save. Use **Save + backup** separately for the current Prompt. |
| 終端 / TUI | 輸入編號改欄位。`g` 伺服器、`r` 供應商、`v` 檢查、`s` 確認儲存、`b` 回復設定、`p` 角色、`q` 取消。Enter a field number or use `g` guilds, `r` provider, `v` validate, `s` save with confirmation, `b` restore settings, `p` Prompt, `q` cancel. |
| 指令 / CLI | 從資料目錄執行 `python -m botmenagerie.setup_wizard list` 查狀態，`provider-guide` 查供應商說明。匯入、回復先預覽。Run the wizard module from the profile directory. Use `list` for field status, `provider-guide` for adapter help, then preview imports and restores before adding `--apply`. |

`botmenagerie providers` 列出供應商。`botmenagerie check` 檢查啟動設定。單獨輸入 `botmenagerie` 等同 `run`，會嘗試連線。以下使用 `<` 的範例是非互動式 shell 輸入重導向，請勿直接貼進 PowerShell。

Use `botmenagerie providers` for the adapter list and `botmenagerie check` to validate startup settings. Running `botmenagerie` with no action defaults to `run` and attempts a connection. Examples with `<` use shell input redirection. Use a compatible shell such as Bash for them. PowerShell does not accept that syntax.

## 檔案、草稿與啟動環境 / File, draft and startup

本篇適用於 v0.3.2。`ask` 只有 `public`，私人選 `public=False`，公開選 `public=True`，省略依 `PUBLIC_DEFAULT`，出廠公開。換版或切回後獲准連線時，請[逐伺服器核對同步](WINDOWS-UPDATE.md#sync)並重開表單，欄位不合即取消。私人只限制 Discord 顯示。初次練習請採[低額度與進階功能關閉的設定](CONFIGURATION.md#daily)。

精靈只讀選定目錄。尚無檔案時標示範本，缺少可推導的行為值時顯示「使用預設」，其餘區分明設、空白無效、必填缺漏、未儲存及條件停用。切換供應商時，未填的 `BASE_URL` 旁會顯示已知內建端點。這些都不能證明現役服務採用該值。

只檢視、預覽或更改他欄不會把缺省欄位補進舊檔。GUI 驗證失敗會定位到能辨識的欄位並保留編輯。CLI `list` 只列狀態。`config-export` 含可推導值與非機密欄位，請私下保管。只匯入實際要改的欄位，重複鍵和憑證遮罩會被拒絕。伺服器編輯、直接欄位、`set`、`guild-import` 與 `config-import` 共用路由防護。若另有分列路由，先核對 `botmenagerie migrate-guilds` 的預演，不能以清空登錄表恢復未經確認的路由。

`python -m botmenagerie.setup_wizard check` validates the file. `botmenagerie check` uses startup precedence, including process variables that override the file. Neither inspects a running bot. A displayed option, a configured switch and adapter support are different. The wizard cannot validate live billing or service access.

## Desktop language / 桌面介面語言

GUI 預設為繁體中文（台灣），尚未建立 `.env` 也適用。頂端的「語言 / Language」可切換「繁體中文」與「English」，包括分頁、欄位說明、Prompt、伺服器設定、備份回復、錯誤、確認及關閉提醒；設定 key、模型 ID 與協定值維持原文。切換會保留未儲存的欄位及 Prompt 編輯，只暫存 canonical `UI_LOCALE`，**按「儲存」後才寫入 `.env`，供下次開啟使用**。缺少必填設定時，請先完成設定再儲存；關閉時可取消捨棄未儲存的變更。

The desktop defaults to Traditional Chinese (`zh-TW`), including a new profile without `.env`. The visible language selector switches the complete desktop to English and preserves unsaved form and Prompt edits. It stages `UI_LOCALE`; **Save** validates and persists it for the next launch. The canonical `UI_LOCALE` field uses the same switch. Keys, model IDs, protocol values and CLI output remain unchanged. TUI/SSH prompts remain English in this release; the GUI language preference does not change model output.

小視窗可使用頂端「設定類別」下拉選單切換所有頁面，也可用 Ctrl+Tab 切換。長表單支援捲軸、滑鼠滾輪，以及 Tab 焦點自動捲入可見範圍。Prompt 工具採雙欄多列排列，避免小視窗裁切操作。備份視窗提供可捲動的時間、類型、來源相對路徑、建立原因與狀態清單，先檢視差異才能繼續回復。

At smaller window sizes, the category selector keeps every page reachable with Ctrl+Tab available for keyboard navigation. Long forms support scrollbars, the mouse wheel and automatic reveal of focused fields. Prompt actions wrap into a two-column grid. The scrollable backup table shows recorded time, kind, relative source, reason and state. Review the local differences before continuing to restore.

## Current Prompt editing

`UI_LOCALE` sets the v0.3.2 GUI, Bot and newly generated role draft language. The TUI and CLI prompts stay in English. Changing the language leaves the existing role and unsaved text alone. `OUTPUT_LOCALE` controls optional answer conversion separately. The preview uses the same trimmed official `BOT_NAME` as startup. Only the literal `{{BOT_NAME}}` expands. Blank names are rejected. An absent name uses the package default. This does not change `COMMAND_GROUP`.

v0.3.2 的 `prompt-show` 讀原文，`prompt-preview` 顯示加入正式名稱後的內容，兩者都可能含私人角色，請只在自己的終端使用。TUI 選 `p` 再選 `v` 可看同樣預覽。角色檔更換後先儲存設定、重載目標，才可寫入或回復。預覽的換行會統一，備份保留原始位元組。

The default running persona is `persona.txt`, selected by `PROMPT_FILE` in `.env`. **Editing the current Prompt does not require creating or activating an additional Prompt file.**

- GUI: open **角色 Prompt** (**Prompt** in English), edit the loaded text, then **儲存並備份** (**Save + backup**). **預覽 / Preview** renders the effective Prompt without writing. **回復 Prompt / Restore Prompt** selects a backup, validates it and creates another backup before restoring the current file. Unsaved Prompt edits must first be saved or discarded. Each write requires confirmation.
- TUI (SSH): select `p`, choose `e` to edit the existing full text or `g` to generate a guided draft, enter replacement lines, finish with `.save` and explicitly confirm. Choose `r` to list backups, explicitly view the local Prompt diff and confirm restoration.
- CLI (offline, from the profile directory):

```sh
python -m botmenagerie.setup_wizard prompt-show
python -m botmenagerie.setup_wizard prompt-preview
python -m botmenagerie.setup_wizard prompt-edit < edited-persona.txt
python -m botmenagerie.setup_wizard prompt-edit --apply < edited-persona.txt
python -m botmenagerie.setup_wizard prompt-backups
python -m botmenagerie.setup_wizard prompt-backups --all
python -m botmenagerie.setup_wizard prompt-backup-preview --backup prompt-backup-EXAMPLE.txt
python -m botmenagerie.setup_wizard prompt-restore --backup prompt-backup-EXAMPLE.txt
python -m botmenagerie.setup_wizard prompt-restore --backup prompt-backup-EXAMPLE.txt --apply
```

Use a UTF-8 role file of at most 64 KiB, including any BOM. Supply text beyond whitespace and BOM characters. NUL is invalid. The same checks apply to preview, save and restore.

<a id="bom-recovery"></a>

If an older editor saved only a BOM and optional whitespace, keep the same file selected. Use **Restore Prompt**, press `p` then `r` in the terminal, or preview `prompt-restore --backup <name>` and add `--apply` after verifying the target. You can also supply a valid replacement to `prompt-edit`. The editor preserves the old bytes before replacing the file. The blank copy cannot be applied as a role. Run `check` after the repair.

If `.save` fails validation in the terminal, press Enter to keep editing, `r` to start over or `q` to cancel. Only a validated draft reaches the confirmation step.

Preview commands validate without writing. `--apply` saves a private backup under ignored `.env.private/prompt-backups/`, then atomically replaces the current selected Prompt; the restore command saves another backup before reverting. The editor refuses path traversal, symbolic links, invalid UTF-8, files larger than 64 KiB and conflicting external edits. Select the intended current Prompt file before loading it. Windows ACL handling should be validated in the actual environment.

`prompt-draft --apply` saves an inactive local draft under `.env.private/`. Adding `--activate` selects the new file for the next start after configuration validation. To import existing role text, paste it into the editor or supply it on stdin to `prompt-edit` for the current target. To use a different existing file, set `PROMPT_FILE` to a safe profile-relative path, save the configuration and reopen the editor before writing. There is no native file picker. For Docker, check the [mount and UID requirements](DEPLOY.md) before use.

角色檔須為 UTF-8，含 BOM 在內最多 64 KiB。請填入實際正文，只有空白或 BOM、含 NUL 的內容都無法預覽、儲存或還原。

若舊版留下只有 BOM 和空白的角色檔，請維持同一個目標，在圖形介面選「回復 Prompt」，或在終端機依序輸入 `p`、`r`。也可先用 `prompt-restore --backup <檔名>` 核對來源，確認後加上 `--apply`，或用 `prompt-edit` 提供有效新文字。精靈會先保留原檔位元，空白副本不能再套用為角色。修復後請執行 `check`。

終端機的 `.save` 驗證失敗時，按 Enter 可保留草稿繼續編輯，輸入 `r` 可重新輸入，`q` 可取消。通過驗證後才會詢問是否寫入。

角色檔可貼入文字、由標準輸入匯入，或在 `PROMPT_FILE` 填入設定目錄下已存在的相對路徑。變更選用檔案時先儲存設定，再重新開啟編輯器核對目標。精靈沒有原生檔案挑選視窗。

**Important:** The default `persona.txt` is repository-tracked. After editing it, inspect `git status` and keep any personal contents out of commits intended for public distribution. Backups and locally selected drafts are excluded from Git and Docker build contexts.

Changing a Prompt on disk does **not** automatically restart the bot. Runtime uses its selected file on the next explicit startup/rebuild, subject to normal deployment approval.

## Discord servers and Provider

GUI: `GUILDS_JSON` → **Edit servers** opens structured channel/permission editing; `PROVIDER` uses the known provider dropdown. All other formal fields remain available in the same GUI.

TUI: `g` edits server/channel policies; `r` guides provider/model/Base URL selection; `s` validates and saves `.env` only after confirmation.

CLI:

```sh
python -m botmenagerie.setup_wizard list
python -m botmenagerie.setup_wizard guild-list
python -m botmenagerie.setup_wizard guild-import < guilds.json
python -m botmenagerie.setup_wizard guild-import --apply < guilds.json
python -m botmenagerie.setup_wizard provider-guide
python -m botmenagerie.setup_wizard check
```

Existing legacy Discord route policies require equivalent migration before changing the canonical registry. Preview never widens access or changes live services. CLI uses stdin for Prompt and guild JSON to keep sensitive values out of process argument lists.

## Security and acceptance status

The [release receipt](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) covers v0.2.0. The [earlier matrix](READINESS-2026-12-19.md) is historical. v0.3.2 uses offline tests. Use disposable profiles with synthetic credentials. Hosted tests require separate owner approval.

## Configuration backup, restore and scriptable import

All official Profile fields use the same validated `.env` document. The GUI includes **Restore .env**, and TUI uses `b` to list/select backed-up configurations. The CLI also supports:

```sh
python -m botmenagerie.setup_wizard config-export
python -m botmenagerie.setup_wizard config-import < settings.json
python -m botmenagerie.setup_wizard config-import --apply < settings.json
python -m botmenagerie.setup_wizard set --key MODEL --stdin-value --apply < model-name.txt
python -m botmenagerie.setup_wizard config-backups
python -m botmenagerie.setup_wizard config-backups --details
python -m botmenagerie.setup_wizard config-backups --details --all
python -m botmenagerie.setup_wizard config-backup-preview --backup .env.setup-backup-EXAMPLE
python -m botmenagerie.setup_wizard config-restore --backup .env.setup-backup-EXAMPLE
python -m botmenagerie.setup_wizard config-restore --backup .env.setup-backup-EXAMPLE --apply
python -m botmenagerie.setup_wizard prompt-generate < guided-fields.json
```

`config-import` reads an object of known keys and string values, validates the full resulting configuration and previews by default. Omit keys to leave them unchanged. `config-export` masks configured credentials as `[set]` and empty ones as empty strings. It still includes other local settings. **Import only the keys you intend to change.** To set concurrency alone, use `{"MAX_CONCURRENT":"4"}` as the entire input. Even after removing `DISCORD_TOKEN` and `API_KEY`, importing the rest of an export may write defaults for settings that were absent. The editor rejects `[set]` as a credential in preview and apply. Empty strings can clear optional keys. Keep input, output and backups private.

`config-export` 會遮住憑證，其他欄位仍可能含有識別資訊。只改同時處理數時，整份輸入只需 `{"MAX_CONCURRENT":"4"}`。即使刪除兩個憑證欄位，匯入整份清單也可能將原先缺少的設定寫成預設值。省略欄位會保留原狀，明示空字串會依欄位規則清空或拒絕。精靈會拒絕把 `[set]` 存為憑證。請用本機備份回復完整設定。

備份清單由 GUI、TUI、CLI 共用：預設顯示**目前目標、已核實來源的最新 5 筆**，由新到舊排列；「顯示全部」／`--all` 才包含更舊的備份、其他 Prompt 來源與舊版匿名備份，沒有自動刪除或保留期限。`config-backups` 維持每行一個檔名；加 `--details` 取得與 `prompt-backups` 相同的逐行 JSON metadata。新備份記錄程式當下的 UTC 時鐘、相對目標、儲存前／回復前原因、大小與整份檔案 SHA-256。此時間是本機程式記錄，並非檔案系統建立時間，metadata 也不是可直接當作設定匯入的內容。

舊版匿名備份的來源及建立時間會明示「未核實」，不會由檔名或 mtime 猜測。可在本機檢視，但不能直接回復；其他目標及完整性不符的備份同樣拒絕回復，不會動到目前檔案。`.env` 差異只列新增／修改／移除的 key，連未知自訂 key 的值也全部遮蔽；Prompt 的文字 diff 只在操作者明確開啟本機預覽時顯示，勿貼到公開日誌或回執。一般清單及 `prompt-restore` 預演只顯示 metadata 與行數摘要。

GUI 選取備份後按「檢視差異」，才會開啟「繼續回復」；切換選取或顯示全部會清除先前審閱。確認明示將覆寫的相對目標及目前／備份版本，先備份現況再取代，之後可用該「回復前」備份撤銷。預覽後目前檔案或備份若變更會拒絕套用，請重新載入並檢視。CLI 保留預演／`--apply` 分離契約；套用前仍重新檢查來源、完整性及目前檔案。

The shared inventory defaults to the five newest verified backups for the current target. Show all / `--all` includes older, other-target and anonymous legacy backups without deleting any file. Recorded UTC is the application's clock, not inferred filesystem creation time. Metadata is descriptive and is not an importable backup payload. Unknown provenance/time, target mismatch and invalid integrity block direct restoration. Local `.env` comparison reports key names only, including unknown custom keys. Prompt text appears only in the explicit local diff view (`prompt-backup-preview`); normal lists and restore previews omit it. Restoration backs up the current version first for undo and rejects changed reviewed versions. CLI keeps its preview / `--apply` contract.

`prompt-generate` accepts an object with `role`, `tasks`, `tone`, `rules`, and `language`, outputs a proposed full text and does not alter any file. Use the current-Prompt editor commands above for real activation. If `PROMPT_FILE` selection changes, save the new `.env` selection and reload before editing or restoring its contents, to avoid editing an unselected file.


## Container build and first-run wheel distinction

Default `persona.txt` is copied into the Docker **image** at build time. Host-side Prompt changes do not alter a running container until the image is rebuilt and replaced in an authorized deployment. Advanced private prompt mount uses the opt-in `compose.prompt.yaml` and requires UID 10001 readable permissions on the private directory/file. Test those permissions inside an isolated container before opting in; the editor itself does not grant Docker access.

With a wheel installed in a clean working directory, use `botmenagerie init` for a preview and `botmenagerie init --apply` to safely create `.env` and default `persona.txt` using packaged resources; existing files are preserved. Then use the shared wizard to manage them and verify with `botmenagerie check`. Initialization does not log in to Discord or send API calls, and it does not create the repository's `.env.example`.

`botmenagerie organize-env` is a separate repository-checkout-only formatter. It requires regular `.env` and `.env.example` files in the current directory and uses that local catalog, without falling back to packaged resources. It is not an installed-profile setup step; wheel users should edit settings through the shared wizard described above.
