# BotMenagerie — English overview

**[Start with your first private reply](QUICKSTART.en.md)** · [Ask examples, files and limits](CONFIGURATION.md#ask-en) · [繁中教學](GETTING-STARTED.zh-TW.md)

**[Download and verify](https://github.com/HaruLerrz/BotMenagerie/releases)** · [v0.3.2 release notes](release-0.3.2/RELEASE.md#english) · [Windows ZIP](WINDOWS-UPDATE.md#kit-en) · [Rebuild and verify](release-0.3.2/README.md)

Use the v0.3.2 files and checksums only if [GitHub Releases](https://github.com/HaruLerrz/BotMenagerie/releases) lists **v0.3.2** as a full release. If it is missing or marked as a pre-release, use the current stable release and its matching guide. For offline candidate checks, use files and checksums from one reviewed commit.

**Updating from v0.3.1?** [Install alongside it](WINDOWS-UPDATE.md#english) and keep the original profile. This version revises search and page reading, links selected video quotes, preserves reply text and isolates external material. Ordinary conversation history is saved only after successful delivery. All six commands remain available. Three automatic cleanup options have been retired.

**v0.3.2 `ask` accepts only `public` for visibility.** Choose `public=False` for a private Discord answer or `public=True` for a channel reply. Omission follows `PUBLIC_DEFAULT`, which ships as public. Providers can still receive private requests. Start with a single owner-only channel, `PUBLIC_DEFAULT=false`, a limit of three attempts per person and service, and advanced features off. See [factory, trial and daily choices](CONFIGURATION.md#daily).

After switching or rolling back, [check sync on every server](WINDOWS-UPDATE.md#english) when authorized to connect. Reopen the form and cancel on any mismatch. `private=True` identifies v0.2.0 only. The [v0.2.0 live trial](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) covered one private text answer on an existing account and a Windows reconnect. v0.3.2 verification is offline.

## Setup

The shared [GUI/TUI/CLI setup wizard](SETUP-PROMPT.md) in this checkout covers 77 settings, Prompt editing and backups. The GUI opens in Traditional Chinese by default and offers English. The terminal wizard uses English. The Windows installer’s `new` command initializes the folder automatically. For a manual package installation, use `botmenagerie init --apply` once in a new working directory. It creates `.env` and `persona.txt` there, preserving an existing persona and refusing to replace an existing `.env`. Run `python -m botmenagerie.setup_wizard gui` or `tui` before `botmenagerie check`. The repository utility `organize-env` also requires `.env.example`, which initialization does not create. The steps below are for development in a source checkout.

Requires Python 3.11+ and a Discord bot application.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: "pip>=26.3.1"
python -m pip install -e '.[test]'
botmenagerie init --apply  # First setup only. Skip if .env exists.
```

Enter and save the test settings, including `GUILDS_JSON`, your owner ID, the Discord token and the correct provider credentials. For an owner-only test use `allow_members: false` inside the guild entry. Set `PUBLIC_DEFAULT=false` and `ABOUT_PUBLIC=false`, keep attempts capped and disable advanced features for the trial. Run each remaining step separately. Only `run` connects the configured bot.

```bash
botmenagerie check
python -m pytest -q
botmenagerie run
```

On Windows use `py -3 -m venv .venv`, `.venv\Scripts\python.exe -m pip ...` and `.venv\Scripts\botmenagerie.exe` from the project directory. Complete the setup before starting the bot.

On a separately authorized Docker host, review [startup, persistence, log rotation and shutdown](DEPLOY.md) before connecting.

```bash
docker compose build
docker compose up -d
docker compose logs --tail=30 bot
```

The Docker image includes only baseline dependencies by default. Set `INSTALL_EXTRAS=all` in `.env` to install Bedrock/Vertex extras at image build time; separately supply cloud credentials/identity. Set `TIMEZONE` to an IANA timezone for daily quota reset (default UTC); see [deployment notes](DEPLOY.md). The bot needs no inbound port.

## Configuration

Edit `persona.txt` to customize the character, and `.env` to set `BOT_NAME` and `COMMAND_GROUP`. Commands are `/<group> ask`, `reset`, `usage`, owner-only `usage_stats`, `help` and `about`. Direct mentions get channel replies. A verified unmentioned text reply needs both reply and message-content permission. Attachment-only replies without an explicit mention do not trigger v0.3.2. Each guild in `GUILDS_JSON` has independent access; `allow_members` defaults to true, `allowed_role_id` to 0. Set a nonzero role ID to restrict members, or `allow_members: false` for owner-only. Explicit existing values are preserved.

Provider presets: `openai`, `onemin`, `azure`, `gemini`, `vertex`, `anthropic`, `bedrock`, `openrouter`, `deepseek`, `groq`, `ollama`, `lmstudio`, and `openai_compatible`. See [provider details](PROVIDERS.md) for endpoint and credential requirements. The `openai_compatible` option uses a user-configured API URL, not a promise of compatibility with every model.

JSON output validates an object (not native JSON Schema support). Text/code/CSV/XLSX attachments are locally extracted for all text adapters. For `PROVIDER=onemin` only, features include mock-tested remote PNG/JPG/WEBP/GIF/PDF/Word upload, Unified web search (model-selected / forced / off), YouTube transcript attempt, and JSON composition with a separate search-source sidecar. Remote provider compatibility and fees still require live verification. Opt-in 1min.AI interactive streaming, a bounded calculator/current-time tool set, and one model-requested search escalation are implemented and mock-tested.

[YouTube evidence](YOUTUBE.md#english-guide) shows transcript status per video, labelled description excerpts and time links for verified selections. Check the original context at each link. Video turns stay out of local history. Replies quote inline model prose only. Extra lookups are off by default.

Non-1min.AI adapters implement opt-in native inline media request encoding for Chat Completions, Anthropic Messages, Gemini/Vertex `generateContent`, and Bedrock Converse. Set `NATIVE_MEDIA_TYPES` to the MIME types actually supported by your selected model and endpoint (empty by default). Example: `image/png,image/jpeg,image/webp,application/pdf`. `NATIVE_MEDIA_MAX_TOTAL_BYTES` limits the combined raw media size (default 8 MiB); tighter provider limits also apply. Files are embedded in a single request, not uploaded to a separate file service, and neither web search nor native tools are implied by enabling media. Mock-tested wire protocols do not certify model availability. See [provider details](PROVIDERS.md).

`EXTRA_ENABLED` gates search, attachments, YouTube and public links alongside their individual switches. JSON validation and history have separate controls. `web=auto` never turns wording into a direct search. Only eligible interactive 1min.AI text requests can offer a search tool. Interactive mode is off by default. A valid model call can add one search request. Choose `web=on` to request search directly where supported, including with remote files or YouTube. Use `web=off` to prevent a search even if the model would choose one. Natural language alone cannot enforce this setting.

With memory enabled, ordinary public turns without quoted material or other sources from the same user, server and channel share context across slash commands, mentions and eligible replies. Private turns stay separate. An eligible model is asked to use the conversation, general knowledge and available local tools first. It can still choose search. The search request omits prior chat and drafts. Local tool results may accompany the question only when the turn received no history. The search turn stays out of memory.

Send YouTube links and ordinary page links in separate questions, even with reading disabled. [Video replies](YOUTUBE.md#english-guide) show source status separately from the unverified Markdown answer.

**Reattach a file to ask about it again.** Files, readable Discord quotes, page reads and videos use only the current turn. No earlier chat is included and the entire exchange stays out of local conversation history. Supply the file, quote or link again to continue. These turns have no local tools or automatic search. Request `web=on` explicitly if your settings and provider support it. Keep page reading separate.

Actual search requests omit history, and the turn stays out of memory even without source metadata. Offering search in ordinary chat leaves memory intact when the model does not use it. Pasting unlabelled text into a normal question uses ordinary chat. Providers may still receive or retain what you send.

[Public link reading](PUBLIC-LINKS.md) defaults to off. With `EXTRA_ENABLED=true` and `URL_READ_ENABLED=true`, all 13 text configurations have an explicit `ask` path with `read_links=true`. This uses at most one model call and none without readable text. A batch allows up to 8 URLs by default, 2 in parallel and 12 seconds including queueing and redirects. Each page is limited to 1 MiB and 1,800 excerpt characters. Only the built-in `onemin` endpoint with `qwen3.7-flash`, interactive mode and a positive tool-round limit can offer automatic selection on a mention or reply. Automatic selection can take one model request plus a second to answer. Only that combination has [limited live link evidence](PROVIDERS.md).

Conversation context is held in memory and is lost on restart. SQLite stores daily attempt counts keyed by user ID and separate [API usage records](USAGE-ACCOUNTING.md) without conversation bodies. Protect the database and its backups. Providers control their own retention and billing. Keep `.env`, credentials, backups and conversations private. See the [MIT license](../LICENSE).

## Discord feature alignment

`BOT_NAME` sets the name in local replies and the instruction to the model. Mena expands only `{{BOT_NAME}}` in the persona and appends the official name as authoritative. Other wording and the original file stay intact. Remove conflicting instructions yourself, since a model can still answer incorrectly. `COMMAND_GROUP`, the Discord account name and server nicknames are independent. All guild routes use `GUILDS_JSON`, with independent single/allowlist/all/denylist and member/role settings. Use `botmenagerie migrate-guilds --apply` to migrate existing configuration; see [guild configuration](CHANNEL-POLICIES.md). A direct mention in a wrong channel receives a local fixed hint only if the actor is eligible and can view and send to the configured target. Cooldown is per guild, source channel and user; slash hints are ephemeral and not subject to the public cooldown. Neither route calls an AI provider. In the authorized channel, same-channel replies without mentions require both the Discord Portal Message Content Intent and `MESSAGE_CONTENT_INTENT=true` plus `REPLY_TO_BOT_ENABLED=true`.

With `REPLY_CONTEXT_ENABLED=true` (default), a same-channel reply with a mention or an eligible reply to this bot without a mention can include readable text as bounded, untrusted data. The bot does not download quoted attachments. When it includes quoted text, the whole turn bypasses chat history. If the text is unavailable, the bot asks you to paste it without contacting the model. A verified reply to this bot with no quotable text can still proceed using your new question. An ordinary question in that case can use chat history if enabled.

Active child threads inherit only the configured parent route when `THREADS_ENABLED=true` (default). Each thread retains its own history, reset scope and hint cooldown. Both parties need View Channel and Send Messages in Threads; the bot also needs Read Message History. Private membership must be present in the local cache or Manage Threads granted. The bot does not explicitly join or unarchive threads. Cached state is checked again before answer delivery; live Discord permission and archive races still require validation.

The response layer splits compatible plain text without dropping content and attaches longer or complex Markdown intact. A truncated ordinary text result is marked; incomplete JSON is rejected. The organized environment template includes bounded operator-adjustable controls. In a repository checkout directory containing regular `.env` and `.env.example` files, `botmenagerie organize-env` is a non-writing preview; add `--apply` to format the existing file with a private backup, keeping every assignment unchanged and missing values as comments. See [configuration and local testing](CONFIGURATION.md) for the settings, provider caveats and local test commands.

## Optional output formatting

By default, replies keep the original language, repeated words, punctuation, emoji and line breaks. Set `OUTPUT_LOCALE=zh-TW` for OpenCC Taiwanese Traditional Chinese, or use `OUTPUT_TERMS_JSON` to specify preferred spellings. The configured bot name, fenced and inline code, URLs and JSON mode remain protected. Set `DISCORD_TABLE_FORMAT=true` to display ordinary pipe tables as lists. Old profiles can keep retired settings in place. The program ignores them even after restoring a backup. For the optional 1min.AI startup check and JSON formatting pass, see [configuration](CONFIGURATION.md).

### Managed role mentions

With Message Content Intent enabled in the Portal and `MESSAGE_CONTENT_INTENT=true`, mentioning this bot’s own Discord-managed role triggers the same request or local channel hint as a direct mention. Ownership is checked using Discord role metadata; no role name or ID configuration is required. Combined mentions trigger once, with unchanged authorization.


## Persistent API accounting

The owner can use `/menagerie usage_stats` for 1, 7 or 30 UTC days. `detailed=true` adds percentiles and feature groups. `export=true` produces a daily aggregate CSV. `usage` counts local attempts in the configured time zone. Missing usage is unknown, and only the provider can confirm charges. See [API accounting](USAGE-ACCOUNTING.md).

Set `UI_LOCALE=en` for the English interface; the default is `zh-TW`. This setting is independent of `OUTPUT_LOCALE` and does not change model output or CSV keys. Provider errors expose only fixed diagnostic codes/HTTP statuses and are not retried automatically.
