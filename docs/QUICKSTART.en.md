# Your first reply with BotMenagerie

Public Preview · 0.2.0.dev12 · [pinned source](https://github.com/HaruLerrz/BotMenagerie/tree/68f603a876c70768c243a824d4ffe021c8d7fd73) · 2026-12-18

You need a private Discord test server you can manage, a computer that stays awake and online, and an eligible API account. This guide uses one channel and one operator. You can follow this guide without editing Python code, using Git, renting a server or installing Docker. New-account signup and a live first reply on this exact preview still need independent verification.

## 1. Set up the two accounts

1. In Discord, create a test server with a text channel named `#mena-test`. Turn on **Developer Mode** in User Settings → Advanced. Copy **your User ID**, the **server ID** and the **channel ID** separately. A guild is a Discord server.
2. In the [Developer Portal](https://discord.com/developers/applications), create an application. On **Bot**, reset the bot token, copy it once and protect it like a password. Keep privileged intents off for this slash-command path. The bot stays offline until the local process runs.
3. On **Installation**, enable **Guild Install**. Use the Discord-provided link with `applications.commands` and `bot` for server installation. Grant **View Channel** and **Send Messages** in the test channel. Avoid Administrator. Open the link, choose **Add to Server**, authorize the test server, and allow your own member account to use application commands there. See [Discord’s setup guide](https://docs.discord.com/developers/quick-start/getting-started).
4. Check [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) and your account's plan and eligibility first. Stay on Free. Stop if asked to add payment or upgrade. In [Cloudflare](https://dash.cloudflare.com/), select your account → Workers AI → Use REST API. Follow the [REST guide](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) to copy the **Account ID** and create a dedicated Workers AI API token for that account with Workers AI Read and Edit. No Worker or AI Gateway is required. The API token and the Discord bot token have separate jobs.

## 2. Install in an empty folder

On Windows, install [Python](https://www.python.org/downloads/windows/) with Tk. In PowerShell, check `py -3.12 --version` first. With the current [Python Install Manager](https://docs.python.org/3/using/windows.html), `py install 3.12` installs the runtime if missing. Use a new folder outside version control and cloud sync. Stop on any error.

```powershell
cd $HOME
mkdir MenaFirst
cd MenaFirst
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/68f603a876c70768c243a824d4ffe021c8d7fd73.zip"
.\.venv\Scripts\botmenagerie.exe init --apply
.\.venv\Scripts\python.exe -m botmenagerie.setup_wizard gui
```

On Linux or macOS with Python 3.11+ and Tk, use the following instead. On a headless terminal replace `gui` with `tui`.

```sh
mkdir -m 700 "$HOME/MenaFirst"
cd "$HOME/MenaFirst"
python3 -m venv .venv
.venv/bin/python -m pip install "https://github.com/HaruLerrz/BotMenagerie/archive/68f603a876c70768c243a824d4ffe021c8d7fd73.zip"
.venv/bin/botmenagerie init --apply
.venv/bin/python -m botmenagerie.setup_wizard gui
```

The virtual environment holds the application. `init --apply` creates `.env` and `persona.txt` in the current directory. Run it once. If `.env` already exists, keep it and reopen the wizard. Protect this folder, including backups.

## 3. Configure the wizard

Select **English** in **語言 / Language**. Use the category selector to move between sections.

- **Identity** → replace the entire masked `DISCORD_TOKEN` value. For `OWNER_USER_ID` use your own user ID. Keep `COMMAND_GROUP=menagerie` and `PROMPT_FILE=persona.txt`.
- **Edit servers** → enter your server ID, mode `single` and the single channel ID. Set **Allow members** to `false` and **Allowed role ID** to `0`. Leave the hint blank. Choose **Stage add / update**, then **Done (save later)**.
- **Interaction** → set `PUBLIC_DEFAULT`, `MESSAGE_CONTENT_INTENT`, `THREADS_ENABLED`, `REPLY_CONTEXT_ENABLED` and `WRONG_CHANNEL_HINT_ENABLED` to `false` for this trial.
- **Provider** → use these four values together. Replace the entire placeholder, including the angle brackets. The adapter appends the [chat path](https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/).

| Field | Value |
| --- | --- |
| `PROVIDER` | `openai_compatible` |
| `MODEL` | `@cf/zai-org/glm-4.7-flash` |
| `API_KEY` | Your Workers AI API token, without a prefix |
| `BASE_URL` | `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1` |

- **History** → try `USER_DAILY_LIMIT=3`, `GROUP_DAILY_LIMIT=3` and `TIMEZONE=UTC`. These cap attempts locally. Only your provider can confirm billing and remaining capacity.
- **Features** → disable `EXTRA_ENABLED` and `HISTORY_ENABLED` for the first question. Do not include attachments or sensitive text.
- **Validate** → **Save** → **Confirm**. This saves settings without starting the service. Keep the default persona for the first run. Later, use **Prompt** → **Preview** → **Save + backup** and restart to apply a new persona. Avoid secrets in prompts.

## 4. Connect and send one question

From the same folder, close the wizard and run these one at a time. On Linux or macOS replace `.\.venv\Scripts\botmenagerie.exe` with `.venv/bin/botmenagerie`.

```powershell
.\.venv\Scripts\botmenagerie.exe check
.\.venv\Scripts\botmenagerie.exe run
```

1. `Configuration OK` confirms local validation only. A compatible endpoint can pass without a key, so check that you filled `API_KEY`. After `run` wait for `Bot connected`.
2. In `#mena-test`, select `/menagerie help` and `/menagerie usage`. These commands do not request AI generation.
3. With quota confirmed, select `/menagerie ask` and enter `Give me one name for a green cat.` in `question`. Choose `private: true` and `web: off`. A private reply limits Discord visibility. Your provider still receives request content, including the persona.
4. Look for a relevant answer. Check `/menagerie usage` and provider usage separately. Press **Ctrl+C** in the terminal to stop. To reconnect, reopen the same folder and run `check` and `run` again, without reinstalling.

If commands are missing, check Guild Install, the server ID and the test channel's permissions. For 401/403 check the token and account, for 404 check the model and base URL, and for 429 wait for capacity. Never share logs containing identifiers, tokens, chat text or account URLs. Rotate exposed keys at their issuer, update the wizard and restart.

[繁中完整教學](GETTING-STARTED.zh-TW.md) · [Free plans and Groq fallback (繁中)](FREE-PROVIDERS.zh-TW.md#groq-備援) · [Advanced configuration](CONFIGURATION.md) · [Provider adapters](PROVIDERS.md) · [Backup and restore](SETUP-PROMPT.md)
