# Setup wizard and current Prompt / 共用設定精靈與角色設定

BotMenagerie provides one shared setup service for desktop GUI, terminal TUI, and scriptable CLI. Its operator profile supplies all official setting fields, runtime validation and Discord provider options; Q栗 uses the same shared implementation with a separate profile. None of the setup actions starts a Discord client or calls an AI provider.

## Current Prompt editing

The default running persona is `persona.txt`, selected by `PROMPT_FILE` in `.env`. **Editing the current Prompt does not require creating or activating an additional Prompt file.**

- GUI: open **角色設定 / Prompt**, edit the loaded text, then **Save current + backup**. This saves the actual selected runtime file after confirmation.
- TUI (SSH): select `p`, choose `e` to edit the existing full text or `g` to generate a guided draft, enter replacement lines, finish with `.save` and explicitly confirm.
- CLI (offline, from repository root):

```sh
python -m botmenagerie.setup_wizard prompt-show
python -m botmenagerie.setup_wizard prompt-edit < edited-persona.txt
python -m botmenagerie.setup_wizard prompt-edit --apply < edited-persona.txt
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
python -m botmenagerie.setup_wizard config-restore --backup .env.setup-backup-EXAMPLE
python -m botmenagerie.setup_wizard config-restore --backup .env.setup-backup-EXAMPLE --apply
python -m botmenagerie.setup_wizard prompt-generate < guided-fields.json
```

`config-import` takes a JSON object of known `KEY: "value"` settings from stdin, validates the *complete* resulting configuration and is preview-only by default. `config-export` replaces secret contents with `[set]` or the empty string; it must not be treated as a recoverable secret backup. `save_env` creates restricted local backup files and detects stale edits before atomic replacement. Restoration validates the saved configuration and creates a new backup of the current file. Do not commit local `.env`, backup files, input JSON containing API keys or tailored Prompt contents.

`prompt-generate` accepts an object with `role`, `tasks`, `tone`, `rules`, and `language`, outputs a proposed full text and does not alter any file. Use the current-Prompt editor commands above for real activation. If `PROMPT_FILE` selection changes, save the new `.env` selection and reload before editing or restoring its contents, to avoid editing an unselected file.


## Container build and first-run wheel distinction

Default `persona.txt` is copied into the Docker **image** at build time. Host-side Prompt changes do not alter a running container until the image is rebuilt and replaced in an authorized deployment. Advanced private prompt mount uses the opt-in `compose.prompt.yaml` and requires UID 10001 readable permissions on the private directory/file. Test those permissions inside an isolated container before opting in; the editor itself does not grant Docker access.

With a wheel installed in a clean working directory, use `botmenagerie init` for a preview and `botmenagerie init --apply` to safely create `.env` and default `persona.txt` using packaged resources; existing files are preserved. Then use the shared wizard to manage them and verify with `botmenagerie check`. Initialization does not log in to Discord or send API calls.
