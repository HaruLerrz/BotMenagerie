# Setup wizard and current Prompt / 共用設定精靈與角色設定

BotMenagerie provides one shared setup service for desktop GUI, terminal TUI, and scriptable CLI. Its operator profile supplies all official setting fields, runtime validation and Discord provider options; Q栗 uses the same shared implementation with a separate profile. None of the setup actions starts a Discord client or calls an AI provider.

## Desktop language / 桌面介面語言

GUI 預設為繁體中文（台灣），尚未建立 `.env` 也適用。頂端的「語言 / Language」可切換「繁體中文」與「English」，包括分頁、欄位說明、Prompt、伺服器設定、備份回復、錯誤、確認及關閉提醒；設定 key、模型 ID 與協定值維持原文。切換會保留未儲存的欄位及 Prompt 編輯，只暫存 canonical `UI_LOCALE`，**按「儲存」後才寫入 `.env`，供下次開啟使用**。缺少必填設定時，請先完成設定再儲存；關閉時可取消捨棄未儲存的變更。

The desktop defaults to Traditional Chinese (`zh-TW`), including a new profile without `.env`. The visible language selector switches the complete desktop to English and preserves unsaved form and Prompt edits. It stages `UI_LOCALE`; **Save** validates and persists it for the next launch. The canonical `UI_LOCALE` field uses the same switch. Keys, model IDs, protocol values and CLI output remain unchanged. TUI/SSH prompts remain English in this release; the GUI language preference does not change model output.

小視窗可使用頂端「設定類別」下拉選單切換所有頁面，也可透過分頁或鍵盤操作。長表單支援捲軸、滑鼠滾輪，以及 Tab 焦點自動捲入可見範圍。Prompt 工具採雙欄多列排列，避免小視窗裁切操作。備份視窗提供可捲動的時間、類型、來源相對路徑、建立原因與狀態清單，先檢視差異才能繼續回復。

At smaller window sizes, the category selector keeps every page reachable alongside the native tabs and keyboard navigation. Long forms support scrollbars, the mouse wheel and automatic reveal of focused fields. Prompt actions wrap into a two-column grid. The scrollable backup table shows recorded time, kind, relative source, reason and state. Review the local differences before continuing to restore.

## Current Prompt editing

The default running persona is `persona.txt`, selected by `PROMPT_FILE` in `.env`. **Editing the current Prompt does not require creating or activating an additional Prompt file.**

- GUI: open **角色 Prompt** (**Prompt** in English), edit the loaded text, then **儲存並備份** (**Save + backup**). **預覽 / Preview** renders the effective Prompt without writing. **回復 Prompt / Restore Prompt** selects a backup, validates it and creates another backup before restoring the current file. Unsaved Prompt edits must first be saved or discarded. Each write requires confirmation.
- TUI (SSH): select `p`, choose `e` to edit the existing full text or `g` to generate a guided draft, enter replacement lines, finish with `.save` and explicitly confirm. Choose `r` to list backups, explicitly view the local Prompt diff and confirm restoration.
- CLI (offline, from repository root):

```sh
python -m botmenagerie.setup_wizard prompt-show
python -m botmenagerie.setup_wizard prompt-edit < edited-persona.txt
python -m botmenagerie.setup_wizard prompt-edit --apply < edited-persona.txt
python -m botmenagerie.setup_wizard prompt-backups
python -m botmenagerie.setup_wizard prompt-backups --all
python -m botmenagerie.setup_wizard prompt-backup-preview --backup prompt-backup-EXAMPLE.txt
python -m botmenagerie.setup_wizard prompt-restore --backup prompt-backup-EXAMPLE.txt
python -m botmenagerie.setup_wizard prompt-restore --backup prompt-backup-EXAMPLE.txt --apply
```

Preview commands validate without writing. `--apply` saves a private backup under ignored `.env.private/prompt-backups/`, then atomically replaces the current selected Prompt; the restore command saves another backup before reverting. The editor refuses path traversal, symbolic links, invalid UTF-8, files larger than 64 KiB and conflicting external edits. Select the intended current Prompt file before loading it. Windows ACL handling should be validated in the actual environment.

A separate optional `prompt-draft` command can export an inactive new draft under `.env.private/`. Selecting a different `PROMPT_FILE` is an advanced Mena setting, unrelated to the Q栗 name correction. If you select a local protected file and run via Docker, review `compose.prompt.yaml`, container UID 10001 access and restrictive host permissions before deployment. The default `persona.txt` works without this override.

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

The candidate remains Draft/Private. Run offline test suites in an isolated virtual environment, and separately verify Windows/macOS/Linux GUI, no-display TUI/CLI, Docker mount/permissions and runtime/Prompt results. Hosted GitHub Actions are manual-only and must not be run without owner approval. Public release also requires dependency/license, Git history, privacy and packaging review. No automatic merge, deployment or publication.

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

`config-import` takes a JSON object of known `KEY: "value"` settings from stdin, validates the *complete* resulting configuration and is preview-only by default. `config-export` replaces secret contents with `[set]` or the empty string; it must not be treated as a recoverable secret backup. `save_env` creates restricted local backup files and detects stale edits before atomic replacement. Restoration validates the saved configuration and creates a new backup of the current file. Do not commit local `.env`, backup files, input JSON containing API keys or tailored Prompt contents.

備份清單由 GUI、TUI、CLI 共用：預設顯示**目前目標、已核實來源的最新 5 筆**，由新到舊排列；「顯示全部」／`--all` 才包含更舊的備份、其他 Prompt 來源與舊版匿名備份，沒有自動刪除或保留期限。`config-backups` 維持每行一個檔名；加 `--details` 取得與 `prompt-backups` 相同的逐行 JSON metadata。新備份記錄程式當下的 UTC 時鐘、相對目標、儲存前／回復前原因、大小與整份檔案 SHA-256。此時間是本機程式記錄，並非檔案系統建立時間，metadata 也不是可直接當作設定匯入的內容。

舊版匿名備份的來源及建立時間會明示「未核實」，不會由檔名或 mtime 猜測。可在本機檢視，但不能直接回復；其他目標及完整性不符的備份同樣拒絕回復，不會動到目前檔案。`.env` 差異只列新增／修改／移除的 key，連未知自訂 key 的值也全部遮蔽；Prompt 的文字 diff 只在操作者明確開啟本機預覽時顯示，勿貼到公開日誌或回執。一般清單及 `prompt-restore` 預演只顯示 metadata 與行數摘要。

GUI 選取備份後按「檢視差異」，才會開啟「繼續回復」；切換選取或顯示全部會清除先前審閱。確認明示將覆寫的相對目標及目前／備份版本，先備份現況再取代，之後可用該「回復前」備份撤銷。預覽後目前檔案或備份若變更會拒絕套用，請重新載入並檢視。CLI 保留預演／`--apply` 分離契約；套用前仍重新檢查來源、完整性及目前檔案。

The shared inventory defaults to the five newest verified backups for the current target. Show all / `--all` includes older, other-target and anonymous legacy backups without deleting any file. Recorded UTC is the application's clock, not inferred filesystem creation time. Metadata is descriptive and is not an importable backup payload. Unknown provenance/time, target mismatch and invalid integrity block direct restoration. Local `.env` comparison reports key names only, including unknown custom keys. Prompt text appears only in the explicit local diff view (`prompt-backup-preview`); normal lists and restore previews omit it. Restoration backs up the current version first for undo and rejects changed reviewed versions. CLI keeps its preview / `--apply` contract.

`prompt-generate` accepts an object with `role`, `tasks`, `tone`, `rules`, and `language`, outputs a proposed full text and does not alter any file. Use the current-Prompt editor commands above for real activation. If `PROMPT_FILE` selection changes, save the new `.env` selection and reload before editing or restoring its contents, to avoid editing an unselected file.


## Container build and first-run wheel distinction

Default `persona.txt` is copied into the Docker **image** at build time. Host-side Prompt changes do not alter a running container until the image is rebuilt and replaced in an authorized deployment. Advanced private prompt mount uses the opt-in `compose.prompt.yaml` and requires UID 10001 readable permissions on the private directory/file. Test those permissions inside an isolated container before opting in; the editor itself does not grant Docker access.

With a wheel installed in a clean working directory, use `botmenagerie init` for a preview and `botmenagerie init --apply` to safely create `.env` and default `persona.txt` using packaged resources; existing files are preserved. Then use the shared wizard to manage them and verify with `botmenagerie check`. Initialization does not log in to Discord or send API calls, and it does not create the repository's `.env.example`.

`botmenagerie organize-env` is a separate repository-checkout-only formatter. It requires regular `.env` and `.env.example` files in the current directory and uses that local catalog, without falling back to packaged resources. It is not an installed-profile setup step; wheel users should edit settings through the shared wizard described above.
