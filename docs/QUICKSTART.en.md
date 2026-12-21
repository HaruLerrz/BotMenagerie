# Your first reply with BotMenagerie

**[v0.2.0 release page](https://github.com/HaruLerrz/BotMenagerie/releases/tag/v0.2.0)** · [Pinned program](https://github.com/HaruLerrz/BotMenagerie/tree/82532fe8f84bed8ec131d56ea619717edd8c1513) · [Review evidence](release-0.2.0/README.md)

**Choose by installation.** The published v0.2.0 Windows ZIP and source `82532fe` use `private=True`. The R4 source branch uses `public=False`. Both limit Discord visibility to you. Cancel if the form does not match the program you started. [Check per-server sync](WINDOWS-UPDATE.md#sync).

**Already have a profile?** Go to [Windows update, reinstall and rollback](WINDOWS-UPDATE.md#english). Keep your existing accounts, environment and data. These first-time instructions use commit `82532fe8f84bed8ec131d56ea619717edd8c1513`. The [older checks](READINESS-2026-12-19.md) cover development builds.

You need a private Discord test server you can manage, a computer that stays awake and online, and an eligible API account. This guide uses one channel and one operator. You can follow this guide without editing Python code, using Git, renting a server or installing Docker. New-account signup and a live first reply with a new account require separate verification.

## 1. Set up the two accounts

1. In Discord, create a private test server with a text channel named `#mena-test`. Turn on **Developer Mode** in **User Settings → Advanced**. Right-click your own name, the server icon and the channel name separately to copy [your user ID, server ID and channel ID](https://support.discord.com/hc/en-us/articles/206346498-Where-can-I-find-my-User-Server-Message-ID). A guild is a Discord server.
2. In the [Developer Portal](https://discord.com/developers/applications), use **New Application**. Check **General Information** to identify your test app. Leave **Interactions Endpoint URL** empty for Gateway delivery. On **Bot**, use **Reset Token** only for this new bot, copy the result once and protect it like a password. Keep all **Privileged Gateway Intents** off. The bot stays offline until the local process runs.
3. On **Installation** under **Installation Contexts**, enable **Guild Install**. Select **Discord Provided Link**. In **Default Install Settings → Guild Install**, add the `applications.commands` and `bot` scopes. Request only channel visibility and permission to send messages. Save any changes. Open the install link, choose **Add to server** if prompted, check the test server and select **Authorize**. Verify **View Channel** and **Send Messages** in the test channel and **Use Application Commands** for your own account. Avoid Administrator. See [Discord’s setup guide](https://docs.discord.com/developers/quick-start/getting-started#adding-scopes-and-bot-permissions).
4. Check [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), eligibility, model access and the account’s billing status. Stay on Workers Free. Stop if costs are unclear or payment is requested. In [Cloudflare](https://dash.cloudflare.com/), go to **Workers AI → Use REST API**. Follow the [REST guide](https://developers.cloudflare.com/workers-ai/get-started/rest-api/). Select **Create a Workers AI API Token**, limit it to this account with Workers AI Read and Edit, then **Create API Token → Copy API Token**. Save it privately and copy **Account ID** under **Get Account ID**. No Worker or AI Gateway is required.

## 2. Install in an empty folder

Choose one method. [Verify the Windows ZIP and run `new`](WINDOWS-UPDATE.md#kit-en). It creates your environment and initializes the profile. Skip the source commands below, open the [wizard](SETUP-PROMPT.md) there and continue with section 3. For a manual installation use the pinned source below instead.

On Windows, get [Python](https://www.python.org/downloads/windows/) with Tk. Use a maintained, patched build of Python 3.11 or later before connecting real accounts. The examples show the 3.12 series used offline. Substitute your chosen version throughout, including `py install 3.12` with the [Python Install Manager](https://docs.python.org/3/using/windows.html) if needed. Updating pip does not update Python. In PowerShell, run `py -3.12 --version` and `py -3.12 -m tkinter`. Check for your chosen version and close the Tk demo window. Use a new folder outside version control and cloud sync. Run one line at a time and stop on any error. The first pip command updates older installers inside this virtual environment. Keep the full `#sha256=` fragment. If the archive hash changes, stop and check the project instructions.

```powershell
Set-Location -LiteralPath $HOME
New-Item -ItemType Directory -Path MenaFirst -ErrorAction Stop
Set-Location -LiteralPath MenaFirst
py -3.12 -m venv .venv-0.2.0
.\.venv-0.2.0\Scripts\python.exe -m pip install --only-binary=:all: "pip>=26.3.1"
.\.venv-0.2.0\Scripts\python.exe -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/82532fe8f84bed8ec131d56ea619717edd8c1513.zip#sha256=c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd"
.\.venv-0.2.0\Scripts\python.exe -m pip check
.\.venv-0.2.0\Scripts\python.exe -m pip show botmenagerie
.\.venv-0.2.0\Scripts\python.exe -I -B -c "import botmenagerie as b; from pathlib import Path; from importlib.metadata import version; from hashlib import sha256; from botmenagerie import page_text as p, setup_wizard as w; print(version('botmenagerie'), b.__version__, p.__file__); print(*(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (p,w)), sep=chr(10))"
```

Look for `No broken requirements found`, both versions equal to `0.2.0`, and a module under `MenaFirst\.venv-0.2.0\Lib\site-packages`. Compare both hashes with the [identity table](WINDOWS-UPDATE.md#identity). Stop on a mismatch. Keep local paths private. Only initialize a fresh profile.

```powershell
.\.venv-0.2.0\Scripts\botmenagerie.exe init --apply
Get-ChildItem -Force -Name
.\.venv-0.2.0\Scripts\python.exe -m botmenagerie.setup_wizard gui
```

If the desktop cannot open, use the terminal wizard in the same folder.

```powershell
.\.venv-0.2.0\Scripts\python.exe -m botmenagerie.setup_wizard tui
```

On Linux or macOS with Python 3.11+ and Tk, use the following instead. Some Linux distributions package venv separately, for example as `python3.12-venv` for Python 3.12. On a headless terminal replace `gui` with `tui`.

```sh
mkdir -m 700 "$HOME/MenaFirst"
cd "$HOME/MenaFirst"
python3 -m venv .venv-0.2.0
.venv-0.2.0/bin/python -m pip install --only-binary=:all: "pip>=26.3.1"
.venv-0.2.0/bin/python -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/82532fe8f84bed8ec131d56ea619717edd8c1513.zip#sha256=c3625e4a06582f4526fc8c4f2059df97fe79b57cf5345d05d8aa370b000443cd"
.venv-0.2.0/bin/python -m pip check
.venv-0.2.0/bin/python -m pip show botmenagerie
.venv-0.2.0/bin/python -I -B -c "import botmenagerie as b; from pathlib import Path; from importlib.metadata import version; from hashlib import sha256; from botmenagerie import page_text as p, setup_wizard as w; print(version('botmenagerie'), b.__version__, p.__file__); print(*(sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (p,w)), sep=chr(10))"
.venv-0.2.0/bin/botmenagerie init --apply
.venv-0.2.0/bin/python -m botmenagerie.setup_wizard gui
```

The virtual environment holds the application. `init --apply` creates `.env` and `persona.txt` in the current directory. Run it once. If `.env` already exists, keep it and reopen the wizard. Protect this folder, including backups.

## 3. Configure the wizard

The 80-field GUI starts in Traditional Chinese. Select **English** in **語言 / Language** and use **Category** to move between sections. Save to retain your language choice.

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

## 4. Connect and send one question

Close the wizard and run the local check from your data folder. If you changed `COMMAND_GROUP`, substitute the new group for `menagerie` throughout. On Linux or macOS replace `.\.venv-0.2.0\Scripts\botmenagerie.exe` with `.venv-0.2.0/bin/botmenagerie`.

```powershell
.\.venv-0.2.0\Scripts\botmenagerie.exe check
```

Continue only after `Configuration OK` and a review of permissions and costs. Stop any old process before starting this one.

```powershell
.\.venv-0.2.0\Scripts\botmenagerie.exe run
```

1. `Configuration OK` confirms local validation only. A compatible endpoint can pass without a key, so check that you filled `API_KEY`. After `run` wait for `Bot connected`.
2. In `#mena-test`, select `/menagerie help`, `/menagerie about` and `/menagerie usage`. These commands do not request AI generation. Expect **Explicit link reading disabled**. The `ask` form always lists `read_links`. Actual reads need `EXTRA_ENABLED`, `URL_READ_ENABLED` and text support. Automatic selection also requires compatible tools. Keep link reading off during setup.
3. With quota confirmed, select `/menagerie ask` and enter `Give me one name for a green cat.` in `question`. For the Windows ZIP or `82532fe` choose `private=True`. Only R4 source uses `public=False`. Keep `web=off` and leave `read_links`, `json_output` and files unset. A private reply limits Discord visibility. The provider still receives your question and persona.
4. Look for a relevant answer. Check `/menagerie usage`, the owner’s `/menagerie usage_stats` (UTC) and provider usage separately. Press **Ctrl+C** in the terminal to stop. To reconnect, return to the same folder and run `check`, `run` and `/menagerie help` without reinstalling.

Missing commands? Check Guild Install, the application, server ID and channel permissions. Sync runs per server. Failure on the first server stops startup. An additional server can log `Additional guild command sync failed` with only a status code while others continue. Check every server. For API errors, verify token and account (401/403), model and base URL (404) or available quota (429). Keep IDs, local paths, tokens, chat text and account URLs private. Rotate exposed keys at their issuer, update the wizard and restart.

**Verification scope**　The [R3 release receipt](https://github.com/HaruLerrz/BotMenagerie/pull/24#issuecomment-7900395978) records one private text response with an existing test account. Usage moved from 0/1 to 1/1 and remained 1/1 after a Windows stop and reconnect. This guide suggests a cap of three. R4 checks were offline. New accounts, general free access, final billing, live page reading, other providers and platforms still need separate checks.

[繁中完整教學](GETTING-STARTED.zh-TW.md) · [Free plans and Groq fallback (繁中)](FREE-PROVIDERS.zh-TW.md#groq-備援) · [Advanced configuration](CONFIGURATION.md) · [Provider adapters](PROVIDERS.md) · [Backup and restore](SETUP-PROMPT.md)
