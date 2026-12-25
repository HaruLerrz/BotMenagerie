# Deployment matrix / 部署平台

Transport is Discord Gateway outbound WebSocket + HTTPS calls to your chosen AI provider. Model execution is usually **remote**, while the bot process runs on the device listed below. For Ollama/LM Studio, you may run the model locally on a sufficiently capable device; BotMenagerie itself has no GPU requirement.

| Target | Suggested workflow | Limitations |
| --- | --- | --- |
| Windows personal PC | Python venv + PowerShell | Bot runs while PC is awake; Python >=3.11 required |
| macOS | Python venv | Bot runs while Mac is awake; use native terminal |
| Linux VPS | Docker Compose or Python with systemd | Suitable for 24/7; secrets in `.env` mode 600; server firewall need not open an inbound port |
| Azure Virtual Machine | Linux VM + Docker Compose | VM uptime and outbound API costs apply; Azure model deployment is a separate service |
| AWS EC2 | Linux VM + Docker Compose | Prefer instance role for Bedrock; do not hardcode credentials |
| Google Compute Engine | Linux VM + Docker Compose | Prefer workload identity for Vertex AI; scope IAM narrowly |
| Raspberry Pi | 64-bit Raspberry Pi OS + Python/Docker | Adequate for a remote-model text bot; local AI model performance is separate |
| Docker | `docker compose up -d --build` | Named data volume; optional Bedrock/Vertex extras and credentials need additional container configuration |

## Release and branch

For production, check [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) and follow the guide for the installed version. Deploy the [v0.3.2 kit](WINDOWS-UPDATE.md#kit-en) only once v0.3.2 is published as a full release. Until then, use the current stable release for production and keep [candidate verification](release-0.3.2/README.md) offline. `ask` accepts only `public`. Choose `public=False` for private Discord display or `public=True` for a channel reply. Omission follows `PUBLIC_DEFAULT` (factory public). Providers may still receive input. `private=True` identifies v0.2.0 only. On every authorized switch or rollback, verify sync per guild, reopen the form and cancel on a mismatch. Start with the [low-quota, owner-only trial](CONFIGURATION.md#daily) and advanced features disabled.

The [v0.2.0 receipt](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) covers one text trial on an existing account. v0.3.2 verification is offline. The examples below do not establish account, price, platform or container coverage.

## First start

1. In a private test server use `bot` and `applications.commands`. Give the bot View Channel and Send Messages in the chosen channel and the operator Use Application Commands. Add Read Message History for quoted context, Attach Files for file output or Send Messages in Threads for permitted threads only when required. Start with slash commands and leave privileged intents off.
2. For a fresh checkout install in a virtual environment as in the [overview](README.en.md). On some Linux distributions install the matching venv package first, such as `python3.12-venv` for Python 3.12. Use `botmenagerie init --apply` only if `.env` is absent. Keep existing profiles intact. Use `python -m botmenagerie.setup_wizard tui` over SSH or `gui` with Tk and a display.
3. Set the owner, provider, model and credentials, then choose a single channel and set `allow_members` to `false` in its `GUILDS_JSON` entry. This per-guild setting governs access when the registry is populated. For a trial set `PUBLIC_DEFAULT=false` and `ABOUT_PUBLIC=false`, cap personal and total attempts and turn optional features off. Follow the [trial column](CONFIGURATION.md#daily).
4. Run `botmenagerie check` locally. Start `botmenagerie run` or Docker Compose only once external access, the account and budget are authorized. Use a separate test app and project with its own data.
5. Check `help`, `about` and `usage`, then reopen the `ask` form on each guild. Verify the field matches the running build before sending anything. [Recheck when switching back](WINDOWS-UPDATE.md#sync). Keep logs private. Review provider usage separately from local counts.

## How Prompt edits reach the running container

The default Dockerfile executes `COPY --chmod=0444 persona.txt ./persona.txt` during image build, so editing the host `persona.txt` with the setup wizard changes the **next build source only**. To make those changes visible, an owner-approved deployment must rebuild the image (for example, `docker compose up -d --build`) and recreate the container. A plain container restart will continue using the old image copy. Never build/restart a running production bot during an offline wizard test.

For advanced `PROMPT_FILE=.env.private/persona-*.txt`, `compose.prompt.yaml` provides an optional read-only bind mount; the root folder does not enter the default image. The container uses **UID 10001**. A host private directory mode 0700 and file mode 0600 owned by another UID are intentionally unreadable to UID10001. Explicitly configure minimum-privilege directory traversal and file read ACL/ownership before enabling that override, with separate container smoke verification. Keep secrets and backups outside image and Git history.

A wheel-installed instance instead uses `botmenagerie init --apply` in an empty working directory to create its local `.env` and `persona.txt` (no existing file is overwritten). Start/setup separately with `python -m botmenagerie.setup_wizard tui` or `gui`. This workflow requires no Discord token for initialization and does not create the repository's `.env.example`; the repository-only `organize-env` command is not part of installed-profile setup.

## Container lifecycle / 變更與停止

Do this only for an authorized instance. Preserve the Compose project name, working directory, selected override files and volume mapping throughout. Changing projects can attach a new empty volume. A local wizard check cannot verify container identity or mount permissions.

| Change | Operation and check |
| --- | --- |
| Stop or take a backup | Run `docker compose stop bot` and confirm the service stopped with `docker compose ps -a`. Stop any other writers. Back up the complete volume and private profile, then check a restored copy separately. Keep the named volume. |
| Updated `.env` or logging | Recreate the container with `docker compose up -d --force-recreate bot`. A restart alone keeps the old environment. Check the intended project and mounted data before reconnecting. |
| Changed source, built-in role or `INSTALL_EXTRAS` | Rebuild and recreate with `docker compose up -d --build --force-recreate bot`. Keep private role text out of any redistributed image. |
| Existing read-only role mount | Use the same `-f compose.yaml -f compose.prompt.yaml` pair on all operations. The override exposes the whole private directory read-only. Keep unrelated private files outside the mount or narrow it. For an edited file at the same path, restart the process to reload. Changed path or mount settings require recreation. |
| Logs and memory | Review a short, private `docker compose logs --tail=30 bot` sample. The checked-in service sets no log rotation policy or host RAM ceiling. Set these per host after measuring workload and disk budget. The 16 MiB tmpfs limit applies only to `/tmp`. |

For a local override, the following example limits log files. Keep the same override list on subsequent operations. Verify driver support, available memory, CPU, concurrency and file workloads on the intended host before adopting limits. The bot keeps conversations in RAM, so a restart clears them. SQLite data survives only on the intended persistent storage.

```yaml
services:
  bot:
    logging:
      driver: local
      options:
        max-size: "10m"
        max-file: "3"
```

See Docker’s [stop](https://docs.docker.com/reference/cli/docker/compose/stop/), [restart](https://docs.docker.com/reference/cli/docker/compose/restart/), [recreation](https://docs.docker.com/reference/cli/docker/compose/up/), [local log rotation](https://docs.docker.com/engine/logging/drivers/local/) and [service settings](https://docs.docker.com/reference/compose-file/container-spec/) references.

設定或日誌輪替改變需重建容器。預設角色烘入映像，內容改變另須重新建置映像。唯讀掛載時先確認實際權限，同路徑的內容修改後要重啟讀入。停機時保留命名資料卷與 SQLite，切回也使用同一專案和卷。記憶體上限依主機實測決定。

## Docker tips

- The example uses UID 10001, a read-only root filesystem, writable temporary storage, no extra Linux capabilities and `botmenagerie_data` at `/app/data` for SQLite quotas and usage. Leave `DATA_DIR=./data` unless a matching writable mount is provided. In an isolated test project verify write access, integrity after restart, Prompt readability and clean exit before relying on this setup.
- For local Ollama on the Docker **host**, set `BASE_URL=http://host.docker.internal:11434/v1`, `ALLOW_INSECURE_HTTP=true`, and ensure the model server is explicitly configured to listen on an interface accessible from Docker. That is network-access-sensitive: don't expose the local model port publicly. On Linux Compose provides the `host-gateway` host alias.
- For Bedrock/Vertex containers, set `INSTALL_EXTRAS=all` and rebuild; supply IAM role/credential chain or workload identity/ADC respectively. The default Compose does not mount cloud credentials.
- `docker compose down -v` removes the named volume. **Do not run it** to upgrade. Back up your own `.env` and data as needed.
- The bot does not need port forwarding; only outbound DNS, HTTPS and Discord Gateway access.

## Production considerations not yet implemented

- Graceful multi-instance leader election/locking, observability dashboards, backoff and provider failover, persistent conversation state, and cloud-native Secret Managers are outside the current implementation.
- See [tested versions and platform gaps](READINESS-2026-12-19.md). Windows offline checks do not establish Docker, macOS, Linux, ARM64 or cloud deployment success. The examples above describe intended configurations.

## Upgrade without replacing live settings

**Windows package users**　Follow the [side-by-side update and rollback guide](WINDOWS-UPDATE.md#english). Stop any existing process and protect your profile and database first. Keep the working directory and the paths in your configuration unchanged. Use `.venv-0.3.2` or `.venv-0.3.2-b` for the second installation. The installer never starts the bot. This guide describes intended operations. No v0.3.2 deployment is included.

Keep the current `.env`, SQLite database and named volume. The packaged template supplies defaults for omitted behavior fields. For a conservative reorder of existing settings in a **repository checkout**, the current directory must contain regular `.env` and `.env.example` files. Run `botmenagerie organize-env`, then `botmenagerie organize-env --apply` only after preview succeeds. The command uses that local repository catalog, not the packaged setup template; missing or unsafe files are refused without changes. For a wheel-installed profile, edit settings with the shared setup wizard instead. Missing settings remain comments. **The organizer uses `.env.backup-*`; the shared setup wizard uses `.env.setup-backup-*`.** These are distinct backup mechanisms, and both are excluded from Git and Docker by `.env.*`. Do not upload backups. POSIX file permissions are 0600; protect Windows directories with appropriate local access controls. Recreate the running bot/container after actual value changes, not merely comment formatting.
