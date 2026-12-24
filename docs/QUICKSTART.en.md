# Your first reply with BotMenagerie

**v0.3.2 is a release candidate.** Use the [v0.3.1 release](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.3.1) and [its quickstart](https://github.com/HaruLerrz/BotMenagerie/blob/v0.3.1/docs/QUICKSTART.en.md) for normal use. For [offline candidate checks](release-0.3.2/README.md), match every file to the same reviewed commit and use synthetic data. Follow the v0.3.2 download and live steps below only after that version appears in [published releases](https://github.com/HaruLerrz/BotMenagerie/releases). [Windows verification](WINDOWS-UPDATE.md#kit-en).

**v0.3.2 `ask` accepts only `public` for visibility.** Select `public=False` for a private Discord reply and `public=True` for the channel. Omission follows `PUBLIC_DEFAULT`, **public out of the box**. Providers can still receive private requests. `private=True` identifies v0.2.0 only. After switching or rolling back, [verify sync in every server](WINDOWS-UPDATE.md#english) when authorized to connect. Reopen the form and cancel if the fields differ.

**Already have a profile?** Follow [Windows update, reinstall and rollback](WINDOWS-UPDATE.md#english). Keep your accounts, environment and data. Never run `init` again.

You need a private Discord test server you can manage, a computer that stays awake and online, and an eligible API account. This guide uses one channel and one operator. You can follow this guide without editing Python code, using Git, renting a server or installing Docker. New-account signup and a live first reply with a new account require separate verification.

## 1. Set up the two accounts

1. In Discord, create a private test server with a text channel named `#mena-test`. Turn on **Developer Mode** in **User Settings → Advanced**. Right-click your own name, the server icon and the channel name separately to copy [your user ID, server ID and channel ID](https://support.discord.com/hc/en-us/articles/206346498-Where-can-I-find-my-User-Server-Message-ID). A guild is a Discord server.
2. In the [Developer Portal](https://discord.com/developers/applications), use **New Application**. Check **General Information** to identify your test app. Leave **Interactions Endpoint URL** empty for Gateway delivery. On **Bot**, use **Reset Token** only for this new bot, copy the result once and protect it like a password. Keep all **Privileged Gateway Intents** off. The bot stays offline until the local process runs.
3. On **Installation** under **Installation Contexts**, enable **Guild Install**. Select **Discord Provided Link**. In **Default Install Settings → Guild Install**, add the `applications.commands` and `bot` scopes. Request only channel visibility and permission to send messages. Save any changes. Open the install link, choose **Add to server** if prompted, check the test server and select **Authorize**. Verify **View Channel** and **Send Messages** in the test channel and **Use Application Commands** for your own account. Avoid Administrator. See [Discord’s setup guide](https://docs.discord.com/developers/quick-start/getting-started#adding-scopes-and-bot-permissions).
4. Check [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), eligibility, model access and the account’s billing status. Stay on Workers Free. Stop if costs are unclear or payment is requested. In [Cloudflare](https://dash.cloudflare.com/), go to **Workers AI → Use REST API**. Follow the [REST guide](https://developers.cloudflare.com/workers-ai/get-started/rest-api/). Select **Create a Workers AI API Token**, limit it to this account with Workers AI Read and Edit, then **Create API Token → Copy API Token**. Save it privately and copy **Account ID** under **Get Account ID**. No Worker or AI Gateway is required.

## 2. Install in an empty folder

On Windows, use a maintained [Python](https://www.python.org/downloads/windows/) 3.11+ with Tk, venv and the Python launcher. These examples use 3.12. Run one line at a time in PowerShell. Stop at any error. Check `py -3.12 --version` and close the test window opened by `py -3.12 -m tkinter`. Choose a private, unsynced location. If any folder already exists, stop and check it.

```powershell
Set-Location -LiteralPath $HOME
New-Item -ItemType Directory -Path MenaFirst -ErrorAction Stop
New-Item -ItemType Directory -Path MenaFiles -ErrorAction Stop
Set-Location -LiteralPath MenaFiles
```

Download `BotMenagerie-0.3.2-Windows.zip` and `SHA256SUMS` from v0.3.2 into `MenaFiles`. [Verify the checksum list and ZIP, then extract](WINDOWS-UPDATE.md#kit-en) into the sibling `MenaKit`. From `MenaFiles` run the next two commands once. Skip them if you have already run `new`.

```powershell
Set-Location -LiteralPath ..\MenaFirst
py -3.12 -I -B ..\MenaKit\install.py new
```

Check [both versions, paths and hashes](WINDOWS-UPDATE.md#identity). `new` already created `.env` and `persona.txt`. For a **manual wheel or sdist** installation instead, follow [B and C](WINDOWS-UPDATE.md#manual) including the single fresh initialization. From the profile directory choose one editor. Close one before opening another.

```powershell
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard gui
.\.venv-0.3.2\Scripts\python.exe -m botmenagerie.setup_wizard tui
```

On Linux or macOS with Python 3.11+ and Tk, use the following instead. Some Linux distributions package venv separately, for example as `python3.12-venv` for Python 3.12. On a headless terminal replace `gui` with `tui`. Download `botmenagerie-0.3.2-py3-none-any.whl` into `$HOME/MenaFiles`. At the prompt enter the version page's **wheel** SHA-256. Stop on any failure. Check both versions, your environment path and the [two module hashes](WINDOWS-UPDATE.md#identity) before initialization.

```sh
mkdir -m 700 "$HOME/MenaFirst"
cd "$HOME/MenaFirst"
python3 -m venv .venv-0.3.2
.venv-0.3.2/bin/python -m pip install --only-binary=:all: "pip>=26.3.1"
.venv-0.3.2/bin/python -I -B -c 'from pathlib import Path; import hashlib, re; h=input("Wheel SHA-256: ").strip().lower(); f=Path("../MenaFiles/botmenagerie-0.3.2-py3-none-any.whl"); raise SystemExit(0 if re.fullmatch("[0-9a-f]{64}",h) and hashlib.sha256(f.read_bytes()).hexdigest()==h else "STOP: wheel mismatch")'
.venv-0.3.2/bin/python -m pip install ../MenaFiles/botmenagerie-0.3.2-py3-none-any.whl
.venv-0.3.2/bin/python -m pip check
.venv-0.3.2/bin/python -m pip show botmenagerie
.venv-0.3.2/bin/python -I -B -c "import botmenagerie as b; from pathlib import Path; from importlib.metadata import version; from hashlib import sha256; from botmenagerie import page_text as p, setup_wizard as w; print(version('botmenagerie'), b.__version__, p.__file__); print(*(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (p,w)), sep=chr(10))"
.venv-0.3.2/bin/botmenagerie init --apply
.venv-0.3.2/bin/python -m botmenagerie.setup_wizard gui
```

The virtual environment holds the application. `init --apply` creates `.env` and `persona.txt` in the current directory. Run it once. If `.env` already exists, keep it and reopen the wizard. Protect this folder, including backups.

## 3. Configure the wizard

**Trial settings** differ from the factory defaults. Keep the first run private, owner-only and low quota. Choose [daily settings](CONFIGURATION.md#daily) separately after the trial.

The GUI starts in Traditional Chinese. The current source tree provides 77 settings. Select **English** in **語言 / Language** and use **Category** to move between sections. Save to retain your language choice.

- **Identity** → replace the entire masked `DISCORD_TOKEN` value. Enter your own user ID as `OWNER_USER_ID`. Keep `BOT_NAME=Menagerie`, `COMMAND_GROUP=menagerie` and `PROMPT_FILE=persona.txt`. The application ID is separate.
- **Edit servers** → enter your server ID, mode `single` and the single channel ID. Set **Allow members** to `false` and **Allowed role ID** to `0`. Leave the hint blank. Choose **Stage add / update**, then **Done (save later)**.
- **Interaction** → set `PUBLIC_DEFAULT`, `ABOUT_PUBLIC`, `MESSAGE_CONTENT_INTENT`, `REPLY_TO_BOT_ENABLED`, `THREADS_ENABLED`, `REPLY_CONTEXT_ENABLED` and `WRONG_CHANNEL_HINT_ENABLED` to `false` for this trial.
- **Provider** → use these four values together. Replace the entire placeholder, including the angle brackets. The adapter appends the [chat path](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/).

| Field | Value |
| --- | --- |
| `PROVIDER` | `openai_compatible` |
| `MODEL` | `@cf/zai-org/glm-4.7-flash` |
| `API_KEY` | Your Workers AI API token, without a prefix |
| `BASE_URL` | `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1` |

- **Provider** → keep `MAX_OUTPUT_TOKENS=2048`. In **History** try `USER_DAILY_LIMIT=3`, `GROUP_DAILY_LIMIT=3` and `TIMEZONE=UTC`. These cap attempts locally. Only your provider can confirm billing and remaining capacity.
- **Features** → set `EXTRA_ENABLED`, `HISTORY_ENABLED`, `URL_READ_ENABLED`, `SEARCH_ENABLED`, `ATTACHMENTS_ENABLED`, `YOUTUBE_ENABLED` and `JSON_ENABLED` to `false`. Set `LOCAL_TOOLS_ENABLED=false` and `AUTO_SEARCH_TOOL_ENABLED=false` for this trial. Both default to `true`. Leave `ONEMIN_INTERACTIVE_ENABLED=false` and `ONEMIN_MODEL_CHECK_ENABLED=false`. These are [trial overrides](CONFIGURATION.md#daily).
- **Validate** → **Save** → **Confirm**. This saves settings without starting the service. Keep the default persona for the first run. Later, use **Prompt** → **Preview** → **Save + backup** and restart to apply edits. The program expands only `{{BOT_NAME}}` and appends the configured name as authoritative. Remove conflicting instructions yourself. The model can still make mistakes. Keep secrets out of the prompt.

**Without Tk**, open the [terminal wizard](SETUP-PROMPT.md#operate). Enter `g` then `a` for a single channel, answer N to Allow members, and keep the role ID at 0. Use `r` for provider, model and base URL. Blank keeps the current value. Set `API_KEY`, credentials and other trial values by field number. Press `v` to validate, `s` then `y` to save and `q` to exit.

## 4. Connect and send one question

Close the wizard and run `check` from the same data folder and environment as `run`. Process variables override settings in the file. If you changed `COMMAND_GROUP`, substitute the new group for `menagerie` throughout. On Linux or macOS replace `.\.venv-0.3.2\Scripts\botmenagerie.exe` with `.venv-0.3.2/bin/botmenagerie`.

```powershell
.\.venv-0.3.2\Scripts\botmenagerie.exe check
```

Continue only after `Configuration OK` and a review of permissions and costs. Stop any old process before starting this one.

```powershell
.\.venv-0.3.2\Scripts\botmenagerie.exe run
```

1. `Configuration OK` confirms local validation only. A compatible endpoint can pass without a key, so check that you filled `API_KEY`. After authorized startup wait for `Bot connected`. Confirm sync in every guild, close any old form and reopen `ask`. Cancel if `public` is missing.
2. In `#mena-test`, select `/menagerie help`, `/menagerie about` and `/menagerie usage`. These commands do not request AI generation. Expect **Explicit link reading disabled**. The `ask` form always lists `read_links`. Actual reads need `EXTRA_ENABLED`, `URL_READ_ENABLED` and text support. Automatic selection also requires compatible tools. Keep link reading off during setup.
3. With quota confirmed, select `/menagerie ask` and enter `Give me one name for a green cat.` in `question`. Select `public=False`. Select **No search** (`web=off`). Omitting `web` selects `auto`. Leave `read_links`, `json_output` and files unset. A private reply limits Discord visibility. The provider still receives your question and persona.
4. Look for a relevant answer. Check `/menagerie usage`, the owner’s `/menagerie usage_stats` (UTC) and provider usage separately. Press **Ctrl+C** in the terminal to stop. To reconnect, return to the same folder and run `check`, `run` and `/menagerie help` without reinstalling.

<a id="next"></a>
### After the first reply

The trial disables optional features. Compare [factory and trial settings](CONFIGURATION.md#daily), model support and costs. Have the owner save only the changes needed, run `check`, restart when authorised and inspect `about`. The Cloudflare text example does not provide built-in search or YouTube.

- **Continue privately.** Select `public=False` in each `/menagerie ask`. Enable history to carry context. Mentions and message replies are public. `/menagerie reset` clears both your private and public local chats in this channel or thread.
- **Bring material.** Compare files with `attachment` and `attachment2`. For a separate page read, choose `read_links=true` and `web=off`. Supply files or links again on follow-up. To request a provider search, choose `web=on` in a supported setup. See [examples, JSON downloads and usage](CONFIGURATION.md#ask-en).
- **Check video evidence.** Put up to three videos in `ask` and leave page reading off. Send other web links separately. Check each transcript status. An excerpt may be all that was obtained. Description excerpts and chapters are separate. Use any linked quote to verify context and corrections. There may be no reliable quote. With readable quotes enabled, replies include only the inline model answer from that page. Resend video links on follow-up. [Video evidence and optional lookup](YOUTUBE.md#english-guide)

Long replies sent as files, JSON and CSV require Attach Files permission. A failed attachment or later page can leave earlier pages visible. An incompletely delivered answer stays out of ordinary history. Check `usage` before trying again.

### Troubleshooting

Missing commands? Check Guild Install, the application, server ID and channel permissions. Sync runs per server. Failure on the first server stops startup. An additional server can log `Additional guild command sync failed` with only a status code while others continue. Check every server. For API errors, verify token and account (401/403), model and base URL (404) or available quota (429). Keep IDs, local paths, tokens, chat text and account URLs private. Rotate exposed keys at their issuer, update the wizard and restart.

**Verification scope**　The [v0.2.0 R3 release receipt](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) records one private text response with an existing test account. Usage moved from 0/1 to 1/1 and remained 1/1 after a Windows stop and reconnect. This guide suggests a cap of three. v0.3.2 checks are offline. New accounts, general free access, final billing, live page reading, other providers and platforms still need separate checks.

[繁中完整教學](GETTING-STARTED.zh-TW.md) · [Free plans and Groq fallback (繁中)](FREE-PROVIDERS.zh-TW.md#groq-備援) · [Advanced configuration](CONFIGURATION.md) · [Provider adapters](PROVIDERS.md) · [Backup and restore](SETUP-PROMPT.md)
