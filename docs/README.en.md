# BotMenagerie — English quickstart

BotMenagerie is a small, configurable Discord AI bot framework. **v0.1.0 is a development release**: text-only provider adapters are implemented and mock-tested. Live provider billing, multimodal features, and cross-platform device tests are not yet complete.

## Setup

Requires Python 3.11+ and a Discord bot application.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
cp .env.example .env
# Fill in your own Discord token, guild/channel/owner IDs, provider, model, and credentials.
botmenagerie check
python -m pytest -q
botmenagerie run
```

On Windows use `py -3 -m venv .venv`, `.venv\Scripts\python.exe -m pip ...`, `Copy-Item .env.example .env`, and `.venv\Scripts\botmenagerie.exe`.

On Docker-enabled Linux hosts:

```bash
docker compose build
docker compose up -d
docker compose logs --tail=30 bot
```

The Docker image includes only baseline dependencies by default. Set `INSTALL_EXTRAS=all` in `.env` to install Bedrock/Vertex extras at image build time; separately supply cloud credentials/identity. Set `TIMEZONE` to an IANA timezone for daily quota reset (default UTC); see [deployment notes](DEPLOY.md). The bot needs no inbound port.

## Configuration

Edit `persona.txt` to customize the character, and `.env` to set `BOT_NAME` and `COMMAND_GROUP`. Commands are `/<group> ask`, `reset`, `usage`, `about`; direct @mentions are also supported. Only the owner in a designated Discord channel may use the bot by default. To opt in server members, set `ALLOW_MEMBERS=true`, optionally restricting by `ALLOWED_ROLE_ID`.

Provider presets: `openai`, `onemin`, `azure`, `gemini`, `vertex`, `anthropic`, `bedrock`, `openrouter`, `deepseek`, `groq`, `ollama`, `lmstudio`, and `openai_compatible`. See [provider details](PROVIDERS.md) for endpoint and credential requirements. The `openai_compatible` option uses a user-configured API URL, not a promise of compatibility with every model.

JSON output validates an ordinary model response: it does **not** imply native JSON Schema support. Image/file attachments, search, tools, streaming, audio and advanced 1min.AI Unified APIs are not implemented in v0.1.0. The general framework cannot claim to support a feature merely because a provider offers it.

The code retains no conversation bodies after process restart. A SQLite database stores only daily request counts. Provider-side retention and billing are controlled by the provider. Do not commit `.env` or publish a private bot's history/assets. MIT license; public distribution still needs final audit.
