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

## First start

1. In a private test server use `bot` and `applications.commands`. Give the bot View Channel and Send Messages in the chosen channel and the operator Use Application Commands. Add Read Message History for quoted context, Attach Files for file output or Send Messages in Threads for permitted threads only when required. Start with slash commands and leave privileged intents off.
2. For a fresh checkout install in a virtual environment as in the [overview](README.en.md). On some Linux distributions install the matching venv package first, such as `python3.12-venv` for Python 3.12. Use `botmenagerie init --apply` only if `.env` is absent. Keep existing profiles intact. Use `python -m botmenagerie.setup_wizard tui` over SSH or `gui` with Tk and a display.
3. Set the owner, provider, model and credentials, then choose a single channel and set `allow_members` to `false` in its `GUILDS_JSON` entry. This per-guild setting governs access when the registry is populated. Use `PUBLIC_DEFAULT=false` for private slash replies.
4. Run `botmenagerie check` locally. Start `botmenagerie run` or Docker Compose only once external access, the account and budget are authorized. Use a separate test app and project with its own data.
5. Follow the [owner check](READINESS-2026-12-19.md#owner-uat). Keep logs private. Review provider usage separately from local counts.

## How Prompt edits reach the running container

The default Dockerfile executes `COPY --chmod=0444 persona.txt ./persona.txt` during image build, so editing the host `persona.txt` with the setup wizard changes the **next build source only**. To make those changes visible, an owner-approved deployment must rebuild the image (for example, `docker compose up -d --build`) and recreate the container. A plain container restart will continue using the old image copy. Never build/restart a running production bot during an offline wizard test.

For advanced `PROMPT_FILE=.env.private/persona-*.txt`, `compose.prompt.yaml` provides an optional read-only bind mount; the root folder does not enter the default image. The container uses **UID 10001**. A host private directory mode 0700 and file mode 0600 owned by another UID are intentionally unreadable to UID10001. Explicitly configure minimum-privilege directory traversal and file read ACL/ownership before enabling that override, with separate container smoke verification. Keep secrets and backups outside image and Git history.

A wheel-installed instance instead uses `botmenagerie init --apply` in an empty working directory to create its local `.env` and `persona.txt` (no existing file is overwritten). Start/setup separately with `python -m botmenagerie.setup_wizard tui` or `gui`. This workflow requires no Discord token for initialization and does not create the repository's `.env.example`; the repository-only `organize-env` command is not part of installed-profile setup.

## Docker tips

- The example uses UID 10001, a read-only root filesystem, writable temporary storage, no extra Linux capabilities and `botmenagerie_data` at `/app/data` for SQLite quotas and usage. Leave `DATA_DIR=./data` unless a matching writable mount is provided. In an isolated test project verify write access, integrity after restart, Prompt readability and clean exit before relying on this setup.
- For local Ollama on the Docker **host**, set `BASE_URL=http://host.docker.internal:11434/v1`, `ALLOW_INSECURE_HTTP=true`, and ensure the model server is explicitly configured to listen on an interface accessible from Docker. That is network-access-sensitive: don't expose the local model port publicly. On Linux Compose provides the `host-gateway` host alias.
- For Bedrock/Vertex containers, set `INSTALL_EXTRAS=all` and rebuild; supply IAM role/credential chain or workload identity/ADC respectively. The default Compose does not mount cloud credentials.
- `docker compose down -v` removes the named volume. **Do not run it** to upgrade. Back up your own `.env` and data as needed.
- The bot does not need port forwarding; only outbound DNS, HTTPS and Discord Gateway access.

## Production considerations not yet implemented

- Graceful multi-instance leader election/locking, observability dashboards, backoff and provider failover, persistent conversation state, and cloud-native Secret Managers are outside this preview.
- See [tested versions and platform gaps](READINESS-2026-12-19.md). Windows offline checks do not establish Docker, macOS, Linux, ARM64 or cloud deployment success. The examples above describe intended configurations.

## Upgrade without replacing live settings

**Windows package users**　Follow the [side-by-side update and rollback guide](WINDOWS-UPDATE.md#english). Stop any existing process and protect your profile and database first. Keep the working directory and the paths in your configuration unchanged. The 0.2.0 release candidate has no published installer asset. Use the verified source in the guides. This review did not test a live deployment.

Keep the current `.env`, SQLite database and named volume. New optional controls have defaults in code. For a conservative reorder of existing settings in a **repository checkout**, the current directory must contain regular `.env` and `.env.example` files. Run `botmenagerie organize-env`, then `botmenagerie organize-env --apply` only after preview succeeds. The command uses that local repository catalog, not the packaged setup template; missing or unsafe files are refused without changes. For a wheel-installed profile, edit settings with the shared setup wizard instead. Missing settings remain comments. **The organizer uses `.env.backup-*`; the shared setup wizard uses `.env.setup-backup-*`.** These are distinct backup mechanisms, and both are excluded from Git and Docker by `.env.*`. Do not upload backups. POSIX file permissions are 0600; protect Windows directories with appropriate local access controls. Recreate the running bot/container after actual value changes, not merely comment formatting.
