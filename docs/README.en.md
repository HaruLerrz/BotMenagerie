# BotMenagerie — English overview

**[Start with your first private reply](QUICKSTART.en.md)** · [繁中教學](GETTING-STARTED.zh-TW.md)

BotMenagerie 0.2.0.dev12 is a Public Preview. The configuration wizard and [optional public link reader](PUBLIC-LINKS.md) are on the main branch. Link reading defaults to off. A stable release, new-account walkthrough and live verification across providers and devices are still pending.

## Setup

The shared [GUI/TUI/CLI setup wizard](SETUP-PROMPT.md) supports local configuration, Prompt editing and backups. For an installed package, use `botmenagerie init --apply` once in a new working directory. It creates `.env` and `persona.txt` there, preserving an existing persona and refusing to replace an existing `.env`. Run `python -m botmenagerie.setup_wizard gui` or `tui` before `botmenagerie check`. The repository utility `organize-env` also requires `.env.example`, which initialization does not create. The steps below are for development in a source checkout.

Requires Python 3.11+ and a Discord bot application.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
botmenagerie init --apply  # First setup only. Skip if .env exists.
```

Enter and save the test settings, including `GUILDS_JSON`, your owner ID, the Discord token and the correct provider credentials. Run each remaining step separately. Only `run` connects the configured bot.

```bash
botmenagerie check
python -m pytest -q
botmenagerie run
```

On Windows use `py -3 -m venv .venv`, `.venv\Scripts\python.exe -m pip ...` and `.venv\Scripts\botmenagerie.exe` from the project directory. Complete the setup before starting the bot.

On Docker-enabled Linux hosts:

```bash
docker compose build
docker compose up -d
docker compose logs --tail=30 bot
```

The Docker image includes only baseline dependencies by default. Set `INSTALL_EXTRAS=all` in `.env` to install Bedrock/Vertex extras at image build time; separately supply cloud credentials/identity. Set `TIMEZONE` to an IANA timezone for daily quota reset (default UTC); see [deployment notes](DEPLOY.md). The bot needs no inbound port.

## Configuration

Edit `persona.txt` to customize the character, and `.env` to set `BOT_NAME` and `COMMAND_GROUP`. Commands are `/<group> ask`, `reset`, `usage`, `about`, `help`; direct @mentions are also supported. Each guild in `GUILDS_JSON` has independent access; `allow_members` defaults to true, `allowed_role_id` to 0. Set a nonzero role ID to restrict members, or `allow_members: false` for owner-only. Explicit existing values are preserved.

Provider presets: `openai`, `onemin`, `azure`, `gemini`, `vertex`, `anthropic`, `bedrock`, `openrouter`, `deepseek`, `groq`, `ollama`, `lmstudio`, and `openai_compatible`. See [provider details](PROVIDERS.md) for endpoint and credential requirements. The `openai_compatible` option uses a user-configured API URL, not a promise of compatibility with every model.

JSON output validates an object (not native JSON Schema support). Text/code/CSV/XLSX attachments are locally extracted for all text adapters. For `PROVIDER=onemin` only, v0.2 adds mock-tested remote PNG/JPG/WEBP/GIF/PDF/Word upload, Unified web search (auto keyword rule / forced / off), YouTube transcript attempt, and JSON composition with a separate search-source sidecar. Remote provider compatibility and fees still require live verification. Opt-in 1min.AI interactive streaming, a bounded calculator/current-time tool set, and one model-requested search escalation are implemented and mock-tested.

For non-1min.AI adapters, dev4 adds native inline media request encoding for Chat Completions, Anthropic Messages, Gemini/Vertex `generateContent`, and Bedrock Converse. Set `NATIVE_MEDIA_TYPES` to the MIME types actually supported by your selected model and endpoint (empty by default). Example: `image/png,image/jpeg,image/webp,application/pdf`. `NATIVE_MEDIA_MAX_TOTAL_BYTES` limits the combined raw media size (default 8 MiB); tighter provider limits also apply. Files are embedded in a single request, not uploaded to a separate file service, and neither web search nor native tools are implied by enabling media. Mock-tested wire protocols do not certify model availability. See [provider details](PROVIDERS.md).

Feature settings: `EXTRA_ENABLED` masters the search/media/YouTube route; `SEARCH_ENABLED`, `ATTACHMENTS_ENABLED`, `YOUTUBE_ENABLED`, `JSON_ENABLED`, and `HISTORY_ENABLED` are independent switches. `false` disables the respective feature without changing the others. Only real provider capabilities are advertised; the default `web=auto` uses a freshness-keyword rule; `ONEMIN_INTERACTIVE_ENABLED=true` additionally allows model-requested search if enabled.

Conversation context is held in memory and is lost on restart. SQLite persists daily request counts and [API usage records](USAGE-ACCOUNTING.md) without conversation bodies. Providers control their own retention and billing. Keep `.env`, credentials, backups and conversations private. See the [MIT license](../LICENSE).

## Discord feature alignment

`BOT_NAME` sets the name in local replies and the instruction to the model. Mena expands only `{{BOT_NAME}}` in the persona and appends the official name as authoritative. Other wording and the original file stay intact. Remove conflicting instructions yourself, since a model can still answer incorrectly. `COMMAND_GROUP`, the Discord account name and server nicknames are independent. All guild routes use `GUILDS_JSON`, with independent single/allowlist/all/denylist and member/role settings. Use `botmenagerie migrate-guilds --apply` to migrate existing configuration; see [guild configuration](CHANNEL-POLICIES.md). A direct mention in a wrong channel receives a local fixed hint only if the actor is eligible and can view and send to the configured target. Cooldown is per guild, source channel and user; slash hints are ephemeral and not subject to the public cooldown. Neither route calls an AI provider. In the authorized channel, same-channel replies without mentions require both the Discord Portal Message Content Intent and `MESSAGE_CONTENT_INTENT=true` plus `REPLY_TO_BOT_ENABLED=true`.

With `REPLY_CONTEXT_ENABLED=true` (default), explicitly replying to a same-channel message and mentioning the bot includes its readable text as bounded, untrusted data. Quoted attachments are not downloaded; unavailable text gets a local prompt to paste it. The raw quote is not retained in local history.

Active child threads inherit only the configured parent route when `THREADS_ENABLED=true` (default). Each thread retains its own history, reset scope and hint cooldown. Both parties need View Channel and Send Messages in Threads; the bot also needs Read Message History. Private membership must be present in the local cache or Manage Threads granted. The bot does not explicitly join or unarchive threads. Cached state is checked again before answer delivery; live Discord permission and archive races still require validation.

The response layer splits compatible plain text without dropping content and attaches longer or complex Markdown intact. A truncated ordinary text result is marked; incomplete JSON is rejected. The organized environment template includes bounded operator-adjustable controls. In a repository checkout directory containing regular `.env` and `.env.example` files, `botmenagerie organize-env` is a non-writing preview; add `--apply` to format the existing file with a private backup, keeping every assignment unchanged and missing values as comments. See [configuration and local testing](CONFIGURATION.md) for the settings, provider caveats and local test commands.

## Optional output formatting

Set `OUTPUT_LOCALE=zh-TW` for OpenCC Taiwanese Traditional Chinese prose normalization, `PROSE_CLEANUP_ENABLED=true` for repeated apology/punctuation/emoji cleanup, and `DISCORD_TABLE_FORMAT=true` for readable lists instead of ordinary pipe tables. `OUTPUT_TERMS_JSON` defines literal spellings and canonical replacements; the configured bot name is protected. JSON mode, fenced/inline code and URLs stay intact. The default keeps the model's original language. Optional 1min.AI model-list startup check and one bounded JSON formatting pass after tool-mode text completion are available; consult [configuration](CONFIGURATION.md).

### Managed role mentions

With Message Content Intent enabled in the Portal and `MESSAGE_CONTENT_INTENT=true`, mentioning this bot’s own Discord-managed role triggers the same request or local channel hint as a direct mention. Ownership is checked using Discord role metadata; no role name or ID configuration is required. Combined mentions trigger once, with unchanged authorization.


## Persistent API accounting

Owner-only `/COMMAND_GROUP usage_stats` supports numeric 1/7/30 UTC days, a concise summary, `detailed:true` for percentiles and feature groups, and `export:true` for anonymous CSV. Existing quota remains intact; optional retention settings are documented in [Persistent API accounting](USAGE-ACCOUNTING.md).

Set `UI_LOCALE=en` for the English interface; the default is `zh-TW`. This setting is independent of `OUTPUT_LOCALE` and does not change model output or CSV keys. Provider errors expose only fixed diagnostic codes/HTTP statuses and are not retried automatically.
