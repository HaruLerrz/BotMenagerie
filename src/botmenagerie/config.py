"""Strict configuration: all identifiers and credentials belong to the operator."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SUPPORTED = (
    "openai", "openrouter", "deepseek", "groq", "ollama", "lmstudio",
    "openai_compatible", "onemin", "azure", "gemini", "vertex", "anthropic", "bedrock",
)
PRESET_URLS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "ollama": "http://127.0.0.1:11434/v1",
    "lmstudio": "http://127.0.0.1:1234/v1",
    "onemin": "https://api.1min.ai/openai/v1",
}


def _bool(raw: str, key: str) -> bool:
    if raw.lower() in ("true", "1", "yes", "on"):
        return True
    if raw.lower() in ("false", "0", "no", "off"):
        return False
    raise ValueError(f"{key} must be true/false")


def _integer(raw: str, key: str, low: int, high: int) -> int:
    try:
        number = int(raw)
    except ValueError as exc:
        raise ValueError(f"{key} must be integer") from exc
    if not low <= number <= high:
        raise ValueError(f"{key} out of range ({low}..{high})")
    return number


def _url(raw: str, *, allow_local: bool = False, allow_insecure: bool = False) -> str:
    value = raw.rstrip("/")
    p = urlsplit(value)
    if p.username or p.password or p.query or p.fragment or not p.hostname:
        raise ValueError("Invalid BASE_URL")
    if p.scheme == "https":
        return value
    if allow_insecure and p.scheme == "http":
        return value
    if allow_local and p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost", "::1"):
        return value
    raise ValueError("BASE_URL requires HTTPS (HTTP only for local loopback)")


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    api_key: str
    base_url: str
    discord_token: str
    guild_id: int
    channel_id: int
    owner_id: int
    bot_name: str
    command_group: str
    system_prompt: str
    allow_members: bool
    allowed_role_id: int
    message_content_intent: bool
    public_default: bool
    user_daily_limit: int
    group_daily_limit: int
    max_concurrent: int
    cooldown_seconds: int
    history_ttl_seconds: int
    history_turns: int
    max_output_tokens: int
    data_dir: Path
    aws_region: str
    google_project: str
    google_location: str
    timezone_name: str
    # Independent administrator switches; feature support is additionally provider gated.
    extra_enabled: bool = True
    search_enabled: bool = True
    attachments_enabled: bool = True
    youtube_enabled: bool = True
    json_enabled: bool = True
    history_enabled: bool = True

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None, *, root: Path | None = None, require_discord: bool = True) -> "Config":
        e = dict(os.environ if env is None else env)
        root = (root or Path.cwd()).resolve()
        read = lambda key, default="": e.get(key, default).strip()
        provider = read("PROVIDER", "openai").lower()
        if provider not in SUPPORTED:
            raise ValueError("PROVIDER is unsupported")
        model = read("MODEL")
        if not model or model.startswith("replace_"):
            raise ValueError("MODEL must be configured")
        api_key = read("API_KEY")
        if not api_key and provider not in ("ollama", "lmstudio", "openai_compatible", "vertex", "bedrock"):
            raise ValueError("API_KEY must be configured for this provider")
        base_url = read("BASE_URL") or PRESET_URLS.get(provider, "")
        if provider in ("azure", "openai_compatible") and not base_url:
            raise ValueError("BASE_URL must be configured for this provider")
        if base_url:
            base_url = _url(base_url, allow_local=provider in ("ollama", "lmstudio", "openai_compatible"),
                            allow_insecure=_bool(read("ALLOW_INSECURE_HTTP", "false"), "ALLOW_INSECURE_HTTP")
                            and provider in ("ollama", "lmstudio", "openai_compatible"))
        token = read("DISCORD_TOKEN")
        if require_discord and (not token or token.startswith("replace_")):
            raise ValueError("DISCORD_TOKEN must be configured")
        guild_id = _integer(read("DISCORD_GUILD_ID", "0"), "DISCORD_GUILD_ID", 0, 10**20)
        channel_id = _integer(read("DISCORD_CHANNEL_ID", "0"), "DISCORD_CHANNEL_ID", 0, 10**20)
        owner_id = _integer(read("OWNER_USER_ID", "0"), "OWNER_USER_ID", 0, 10**20)
        if require_discord and not all((guild_id, channel_id, owner_id)):
            raise ValueError("DISCORD_GUILD_ID, DISCORD_CHANNEL_ID, OWNER_USER_ID are required")
        group = read("COMMAND_GROUP", "menagerie").lower()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", group):
            raise ValueError("COMMAND_GROUP must be a lowercase Discord slash name")
        bot_name = read("BOT_NAME", "Menagerie")
        if not bot_name or len(bot_name) > 64:
            raise ValueError("BOT_NAME must be 1..64 characters")
        persona = Path(read("PROMPT_FILE", "persona.txt"))
        if not persona.is_absolute():
            persona = root / persona
        if persona.is_symlink() or not persona.is_file() or persona.stat().st_size > 64 * 1024:
            raise ValueError("PROMPT_FILE missing, symlinked, or too large")
        system_prompt = persona.read_text(encoding="utf-8").strip()
        if not system_prompt:
            raise ValueError("PROMPT_FILE is empty")
        data_dir = Path(read("DATA_DIR", "./data"))
        if not data_dir.is_absolute():
            data_dir = root / data_dir
        allow_members = _bool(read("ALLOW_MEMBERS", "false"), "ALLOW_MEMBERS")
        allowed_role = _integer(read("ALLOWED_ROLE_ID", "0"), "ALLOWED_ROLE_ID", 0, 10**20)
        timezone_name = read("TIMEZONE", "UTC")
        try:
            ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("TIMEZONE must be an IANA timezone, e.g. UTC or Asia/Taipei") from exc
        if provider == "vertex" and not read("GOOGLE_CLOUD_PROJECT"):
            raise ValueError("GOOGLE_CLOUD_PROJECT required for Vertex AI")
        if provider == "bedrock" and not read("AWS_REGION"):
            raise ValueError("AWS_REGION required for Bedrock")
        return cls(
            provider=provider, model=model, api_key=api_key, base_url=base_url,
            discord_token=token, guild_id=guild_id, channel_id=channel_id,
            owner_id=owner_id, bot_name=bot_name, command_group=group, system_prompt=system_prompt,
            allow_members=allow_members, allowed_role_id=allowed_role,
            message_content_intent=_bool(read("MESSAGE_CONTENT_INTENT", "false"), "MESSAGE_CONTENT_INTENT"),
            public_default=_bool(read("PUBLIC_DEFAULT", "true"), "PUBLIC_DEFAULT"),
            user_daily_limit=_integer(read("USER_DAILY_LIMIT", "0"), "USER_DAILY_LIMIT", 0, 100000),
            group_daily_limit=_integer(read("GROUP_DAILY_LIMIT", "0"), "GROUP_DAILY_LIMIT", 0, 1000000),
            max_concurrent=_integer(read("MAX_CONCURRENT", "3"), "MAX_CONCURRENT", 1, 20),
            cooldown_seconds=_integer(read("COOLDOWN_SECONDS", "3"), "COOLDOWN_SECONDS", 0, 3600),
            history_ttl_seconds=_integer(read("HISTORY_TTL_SECONDS", "86400"), "HISTORY_TTL_SECONDS", 60, 604800),
            history_turns=_integer(read("HISTORY_TURNS", "20"), "HISTORY_TURNS", 1, 100),
            max_output_tokens=_integer(read("MAX_OUTPUT_TOKENS", "2048"), "MAX_OUTPUT_TOKENS", 64, 32768),
            data_dir=data_dir.resolve(),
            aws_region=read("AWS_REGION"),
            google_project=read("GOOGLE_CLOUD_PROJECT"),
            google_location=read("GOOGLE_CLOUD_LOCATION", "us-central1"),
            timezone_name=timezone_name,
            extra_enabled=_bool(read("EXTRA_ENABLED", "true"), "EXTRA_ENABLED"),
            search_enabled=_bool(read("SEARCH_ENABLED", "true"), "SEARCH_ENABLED"),
            attachments_enabled=_bool(read("ATTACHMENTS_ENABLED", "true"), "ATTACHMENTS_ENABLED"),
            youtube_enabled=_bool(read("YOUTUBE_ENABLED", "true"), "YOUTUBE_ENABLED"),
            json_enabled=_bool(read("JSON_ENABLED", "true"), "JSON_ENABLED"),
            history_enabled=_bool(read("HISTORY_ENABLED", "true"), "HISTORY_ENABLED"),
        )

    def public_description(self) -> str:
        return f"{self.bot_name} · {self.provider} / {self.model}"
