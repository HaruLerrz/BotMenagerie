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

1. Create a Discord application and bot, grant minimal `applications.commands` and `bot` scopes. In a test server give View Channel, Send Messages, Read Message History, Use Application Commands, and Attach Files. For active child threads also grant Send Messages in Threads; private threads need verified membership (or Manage Threads, only if already appropriate). For direct `@` prompts, ensure mention text is accessible; optional Message Content Intent requires both Portal permission and env toggle.
2. `cp .env.example .env`, set a long-lived token and your own IDs; never commit `.env`. For Windows, `Copy-Item .env.example .env`.
3. Set `ALLOW_MEMBERS=false` and do the initial private/owner-only smoke test.
4. After verifying your provider account has API access/budget, run `botmenagerie check`, then `botmenagerie run` or Docker Compose.
5. Test `/<COMMAND_GROUP> ask`, `reset`, `usage`, and long replies. Test JSON with a trivial object. Model-specific JSON accuracy is not guaranteed.

## How Prompt edits reach the running container

The default Dockerfile executes `COPY --chmod=0444 persona.txt ./persona.txt` during image build, so editing the host `persona.txt` with the setup wizard changes the **next build source only**. To make those changes visible, an owner-approved deployment must rebuild the image (for example, `docker compose up -d --build`) and recreate the container. A plain container restart will continue using the old image copy. Never build/restart a running production bot during an offline wizard test.

For advanced `PROMPT_FILE=.env.private/persona-*.txt`, `compose.prompt.yaml` provides an optional read-only bind mount; the root folder does not enter the default image. The container uses **UID 10001**. A host private directory mode 0700 and file mode 0600 owned by another UID are intentionally unreadable to UID10001. Explicitly configure minimum-privilege directory traversal and file read ACL/ownership before enabling that override, with separate container smoke verification. Keep secrets and backups outside image and Git history.

A wheel-installed instance instead uses `botmenagerie init --apply` in an empty working directory to create its local `.env` and `persona.txt` (no existing file is overwritten). Start/setup separately with `python -m botmenagerie.setup_wizard tui` or `gui`. This workflow requires no Discord token for initialization and does not create the repository's `.env.example`; the repository-only `organize-env` command is not part of installed-profile setup.

## Docker tips

- Set `INSTALL_EXTRAS=all` in `.env` before `docker compose build` when you need Bedrock or Vertex SDK dependencies. The Compose file runs as a non-root user, read-only filesystem, no Linux capabilities, and a named `botmenagerie_data` volume for the SQLite daily request count.
- For local Ollama on the Docker **host**, set `BASE_URL=http://host.docker.internal:11434/v1`, `ALLOW_INSECURE_HTTP=true`, and ensure the model server is explicitly configured to listen on an interface accessible from Docker. That is network-access-sensitive: don't expose the local model port publicly. On Linux Compose provides the `host-gateway` host alias.
- For Bedrock/Vertex containers, set `INSTALL_EXTRAS=all` and rebuild; supply IAM role/credential chain or workload identity/ADC respectively. The default Compose does not mount cloud credentials.
- `docker compose down -v` removes the named volume. **Do not run it** to upgrade. Back up your own `.env` and data as needed.
- The bot does not need port forwarding; only outbound DNS, HTTPS and Discord Gateway access.

## Production considerations not yet implemented

- Graceful multi-instance leader election/locking, observability dashboards, backoff and provider failover, persistent conversation state, and cloud-native Secret Managers are not part of v0.1.0.
- This project has only source-level and mock tests on the author's current environment. OS/cloud/Raspberry Pi deployment paths need their own practical smoke tests before claiming certification.

## Upgrade without replacing live settings

Keep the current `.env`, SQLite database and named volume. New optional controls have defaults in code. For a conservative reorder of existing settings in a **repository checkout**, the current directory must contain regular `.env` and `.env.example` files. Run `botmenagerie organize-env`, then `botmenagerie organize-env --apply` only after preview succeeds. The command uses that local repository catalog, not the packaged setup template; missing or unsafe files are refused without changes. For a wheel-installed profile, edit settings with the shared setup wizard instead. Missing settings remain comments. **The organizer uses `.env.backup-*`; the shared setup wizard uses `.env.setup-backup-*`.** These are distinct backup mechanisms, and both are excluded from Git and Docker by `.env.*`. Do not upload backups. POSIX file permissions are 0600; protect Windows directories with appropriate local access controls. Recreate the running bot/container after actual value changes, not merely comment formatting.
