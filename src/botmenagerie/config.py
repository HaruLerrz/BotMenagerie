"""Strict configuration: all identifiers and credentials belong to the operator."""
from __future__ import annotations

import os
import re
import json
from string import Formatter

from .channel_policy import GuildRoute, ChannelPolicy, parse_additional_guilds, parse_policies, parse_guilds
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .assets import NATIVE_MEDIA_TYPES, MAX_NATIVE_TOTAL_BYTES
from .output import parse_locale, parse_terms, parse_emoji
from .ui import parse_ui_locale
from .setup_model import behavior_defaults

SUPPORTED = (
    "openai", "openrouter", "deepseek", "groq", "ollama", "lmstudio",
    "openai_compatible", "onemin", "azure", "gemini", "vertex", "anthropic", "bedrock",
)
KEY_OPTIONAL = frozenset(("ollama", "lmstudio", "openai_compatible", "vertex", "bedrock"))
ENDPOINT_REQUIRED = frozenset(("azure", "openai_compatible"))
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
    try:
        p = urlsplit(value)
        if p.port == 0:
            raise ValueError
    except ValueError:
        raise ValueError("Invalid BASE_URL") from None
    if (p.username is not None or p.password is not None or p.query or p.fragment or not p.hostname
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise ValueError("Invalid BASE_URL")
    if p.scheme == "https":
        return value
    if allow_insecure and p.scheme == "http":
        return value
    if allow_local and p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost", "::1"):
        return value
    raise ValueError("BASE_URL requires HTTPS (HTTP only for local loopback)")


def _native_media_types(raw: str, provider: str) -> frozenset[str]:
    if not raw:
        return frozenset()
    items = [x.strip().lower() for x in raw.split(',')]
    if len(items) != len(set(items)) or set(items) - NATIVE_MEDIA_TYPES:
        raise ValueError("NATIVE_MEDIA_TYPES must list unique supported MIME types (PNG, JPEG, WebP, PDF)")
    if provider == 'onemin':
        raise ValueError("NATIVE_MEDIA_TYPES is for inline native adapters; 1min.AI uses its existing asset route")
    return frozenset(items)


def _additional_guilds(raw: str, primary: int) -> tuple[GuildRoute, ...]:
    return parse_additional_guilds(raw, (primary,))

DEFAULT_HINT = "{bot_name} is waiting in {channel}. You can find me there!"


def _hint_template(raw: str) -> str:
    try:
        fields = set()
        if not raw or len(raw) > 500 or any(ord(c) < 32 or ord(c) == 127 for c in raw):
            raise ValueError
        for _, name, spec, conversion in Formatter().parse(raw):
            if name is not None:
                if name not in {"bot_name", "channel"} or spec or conversion:
                    raise ValueError
                fields.add(name)
        if fields != {"bot_name", "channel"}:
            raise ValueError
        if len(raw.format(bot_name="x" * 128, channel="<#" + "0" * 20 + ">")) > 1000:
            raise ValueError
        return raw
    except (ValueError, KeyError, IndexError):
        raise ValueError("WRONG_CHANNEL_HINT_TEMPLATE requires {bot_name} and {channel}; no other fields or formatting") from None


@dataclass(frozen=True)
class Config:
    provider: str
    model: str
    api_key: str = field(repr=False)
    base_url: str
    discord_token: str = field(repr=False)
    guild_id: int
    channel_id: int
    owner_id: int
    bot_name: str
    command_group: str
    system_prompt: str = field(repr=False)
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
    usage_detail_days: int = 30
    usage_daily_days: int = 365
    usage_max_detail_rows: int = 100000
    additional_guilds: tuple[GuildRoute, ...] = ()
    guild_channel_policies: tuple[ChannelPolicy, ...] = ()
    reply_to_bot_enabled: bool = True
    reply_context_enabled: bool = True
    threads_enabled: bool = True
    wrong_channel_hint_enabled: bool = True
    wrong_channel_hint_cooldown_seconds: int = 600
    wrong_channel_hint_cache_capacity: int = 10000
    wrong_channel_hint_template: str = DEFAULT_HINT
    about_public: bool = False
    history_chars: int = 35000
    history_capacity: int = 500
    cooldown_cache_capacity: int = 10000
    question_max_chars: int = 6000
    combined_max_chars: int = 80000
    context_max_chars: int = 90000
    attachment_max_bytes: int = 8 * 1024 * 1024
    attachment_max_count: int = 2
    attachment_max_text_chars: int = 35000
    attachment_read_timeout_seconds: int = 30
    attachment_parse_concurrent: int = 1
    reply_chunk_units: int = 1750
    reply_max_parts: int = 8
    reply_file_max_bytes: int = 7 * 1024 * 1024
    progress_update_seconds: int = 3
    progress_preview_chars: int = 800
    onemin_interactive_enabled: bool = False
    local_tools_enabled: bool = True
    auto_search_tool_enabled: bool = True
    tool_max_rounds: int = 3
    tool_max_calls: int = 4
    onemin_rate_limit_per_minute: int = 50
    onemin_search_sites: int = 5
    onemin_search_max_words: int = 2000
    onemin_timeout_seconds: int = 125
    native_media_types: frozenset[str] = frozenset()
    native_media_max_total_bytes: int = 8 * 1024 * 1024
    ui_locale: str = "zh-TW"
    output_locale: str = "none"
    output_terms: tuple[tuple[str, str], ...] = ()
    prose_cleanup_enabled: bool = False
    collapse_emoji: tuple[str, ...] = ()
    remove_emoji: tuple[str, ...] = ()
    discord_table_format: bool = False
    onemin_model_check_enabled: bool = False
    url_read_enabled: bool = False
    url_read_max_links: int = 8

    @property
    def guild_routes(self) -> tuple[GuildRoute, ...]:
        return (GuildRoute(self.guild_id, self.channel_id, self.allow_members, self.allowed_role_id), *self.additional_guilds)

    def route_for(self, guild_id: int | None) -> GuildRoute | None:
        return next((route for route in self.guild_routes if route.guild_id and route.guild_id == guild_id), None)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None, *, root: Path | None = None, require_discord: bool = True) -> "Config":
        e = dict(os.environ if env is None else env)
        root = (root or Path.cwd()).resolve()
        defaults = behavior_defaults()

        def read(key, fallback=""):
            return e.get(key, defaults.get(key, fallback)).strip()

        # This is a Compose build argument, never a runtime package installer.
        if read("INSTALL_EXTRAS") not in ("none", "all"):
            raise ValueError("INSTALL_EXTRAS must be none or all")
        provider = read("PROVIDER").lower()
        if provider not in SUPPORTED:
            raise ValueError("PROVIDER is unsupported")
        model = read("MODEL")
        if not model or model.startswith("replace_"):
            raise ValueError("MODEL must be configured")
        api_key = read("API_KEY")
        # The wizard exports configured secrets as "[set]". Never save or use that marker.
        if api_key == "[set]" or api_key.startswith("replace_"):
            raise ValueError("API_KEY must be configured, not a placeholder")
        if not api_key and provider not in KEY_OPTIONAL:
            raise ValueError("API_KEY must be configured for this provider")
        base_url = read("BASE_URL") or PRESET_URLS.get(provider, "")
        if provider in ENDPOINT_REQUIRED and not base_url:
            raise ValueError("BASE_URL must be configured for this provider")
        insecure = _bool(read("ALLOW_INSECURE_HTTP"), "ALLOW_INSECURE_HTTP")
        if base_url:
            local = provider in ("ollama", "lmstudio", "openai_compatible")
            base_url = _url(base_url, allow_local=local, allow_insecure=insecure and local)
        token = read("DISCORD_TOKEN")
        if require_discord and (not token or token == "[set]" or token.startswith("replace_")):
            raise ValueError("DISCORD_TOKEN must be configured")
        unified, unified_policies = parse_guilds(read("GUILDS_JSON"))
        owner_id = _integer(read("OWNER_USER_ID", "0"), "OWNER_USER_ID", 0, 10**20)
        if unified:
            guild_id, channel_id = unified[0].guild_id, unified[0].channel_id
        else:
            guild_id = _integer(read("DISCORD_GUILD_ID", "0"), "DISCORD_GUILD_ID", 0, 10**20)
            channel_id = _integer(read("DISCORD_CHANNEL_ID", "0"), "DISCORD_CHANNEL_ID", 0, 10**20)
        if require_discord and not owner_id:
            raise ValueError("OWNER_USER_ID is required")
        if require_discord and not (unified or (guild_id and channel_id)):
            raise ValueError("GUILDS_JSON must configure an authorized guild")
        group = read("COMMAND_GROUP").lower()
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", group):
            raise ValueError("COMMAND_GROUP must be a lowercase Discord slash name")
        bot_name = read("BOT_NAME")
        if not bot_name or len(bot_name) > 64 or any(ord(c) < 32 or ord(c) == 127 for c in bot_name):
            raise ValueError("BOT_NAME must be 1..64 characters")
        persona = Path(read("PROMPT_FILE"))
        if not persona.is_absolute():
            persona = root / persona
        if persona.is_symlink() or not persona.is_file() or persona.stat().st_size > 64 * 1024:
            raise ValueError("PROMPT_FILE missing, symlinked, or too large")
        system_prompt = persona.read_text(encoding="utf-8").strip()
        if not system_prompt:
            raise ValueError("PROMPT_FILE is empty")
        # Only the documented literal placeholder is expanded, never arbitrary format fields.
        # Identity configuration is authoritative even if the persona contains a different name.
        system_prompt = (system_prompt.replace("{{BOT_NAME}}", bot_name) +
                         "\n\nOfficial bot name (authoritative; use it when referring to yourself): " +
                         json.dumps(bot_name, ensure_ascii=False) +
                         ". Other persona instructions must not rename this bot.")
        if not read("DATA_DIR"):
            raise ValueError("DATA_DIR requires a nonempty path")
        data_dir = Path(read("DATA_DIR"))
        if not data_dir.is_absolute():
            data_dir = root / data_dir
        if unified:
            allow_members, allowed_role = unified[0].allow_members, unified[0].allowed_role_id
        else:
            allow_members = _bool(read("ALLOW_MEMBERS", "true"), "ALLOW_MEMBERS")
            allowed_role = _integer(read("ALLOWED_ROLE_ID", "0"), "ALLOWED_ROLE_ID", 0, 10**20)
        timezone_name = read("TIMEZONE")
        try:
            ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("TIMEZONE must be an IANA timezone, e.g. UTC or Asia/Taipei") from exc
        google_location = read("GOOGLE_CLOUD_LOCATION")
        if provider == "vertex":
            if not read("GOOGLE_CLOUD_PROJECT"):
                raise ValueError("GOOGLE_CLOUD_PROJECT required for Vertex AI")
            # A regional value becomes part of an authenticated API hostname.
            if not re.fullmatch(r"(?:global|[a-z][a-z0-9]*(?:-[a-z0-9]+)+)", google_location) or len(google_location) > 63:
                raise ValueError("GOOGLE_CLOUD_LOCATION must be a region name or global")
        if provider == "bedrock" and not read("AWS_REGION"):
            raise ValueError("AWS_REGION required for Bedrock")
        question_max = _integer(read("QUESTION_MAX_CHARS"), "QUESTION_MAX_CHARS", 1, 6000)
        combined_max = _integer(read("COMBINED_MAX_CHARS"), "COMBINED_MAX_CHARS", question_max, 80000)
        context_max = _integer(read("CONTEXT_MAX_CHARS"), "CONTEXT_MAX_CHARS", combined_max, 90000)
        usage_detail_days = _integer(read("USAGE_DETAIL_DAYS"), "USAGE_DETAIL_DAYS", 1, 90)
        usage_daily_days = _integer(read("USAGE_DAILY_DAYS"), "USAGE_DAILY_DAYS", usage_detail_days, 730)
        usage_max_detail_rows = _integer(read("USAGE_MAX_DETAIL_ROWS"), "USAGE_MAX_DETAIL_ROWS", 100, 250000)
        if unified:
            additional, policies = unified[1:], unified_policies
        else:
            additional = _additional_guilds(read("ADDITIONAL_GUILDS_JSON", "[]"), guild_id)
            policies = parse_policies(read("GUILD_CHANNEL_POLICIES_JSON", "[]"), (guild_id, *(r.guild_id for r in additional)))
        return cls(
            provider=provider, model=model, api_key=api_key, base_url=base_url,
            discord_token=token, guild_id=guild_id, channel_id=channel_id,
            owner_id=owner_id, bot_name=bot_name, command_group=group, system_prompt=system_prompt,
            allow_members=allow_members, allowed_role_id=allowed_role,
            message_content_intent=_bool(read("MESSAGE_CONTENT_INTENT"), "MESSAGE_CONTENT_INTENT"),
            public_default=_bool(read("PUBLIC_DEFAULT"), "PUBLIC_DEFAULT"),
            user_daily_limit=_integer(read("USER_DAILY_LIMIT"), "USER_DAILY_LIMIT", 0, 100000),
            group_daily_limit=_integer(read("GROUP_DAILY_LIMIT"), "GROUP_DAILY_LIMIT", 0, 1000000),
            max_concurrent=_integer(read("MAX_CONCURRENT"), "MAX_CONCURRENT", 1, 20),
            cooldown_seconds=_integer(read("COOLDOWN_SECONDS"), "COOLDOWN_SECONDS", 0, 3600),
            history_ttl_seconds=_integer(read("HISTORY_TTL_SECONDS"), "HISTORY_TTL_SECONDS", 60, 604800),
            history_turns=_integer(read("HISTORY_TURNS"), "HISTORY_TURNS", 1, 100),
            max_output_tokens=_integer(read("MAX_OUTPUT_TOKENS"), "MAX_OUTPUT_TOKENS", 64, 32768),
            data_dir=data_dir.resolve(),
            aws_region=read("AWS_REGION"),
            google_project=read("GOOGLE_CLOUD_PROJECT"),
            google_location=google_location,
            timezone_name=timezone_name,
            extra_enabled=_bool(read("EXTRA_ENABLED"), "EXTRA_ENABLED"),
            search_enabled=_bool(read("SEARCH_ENABLED"), "SEARCH_ENABLED"),
            attachments_enabled=_bool(read("ATTACHMENTS_ENABLED"), "ATTACHMENTS_ENABLED"),
            youtube_enabled=_bool(read("YOUTUBE_ENABLED"), "YOUTUBE_ENABLED"),
            json_enabled=_bool(read("JSON_ENABLED"), "JSON_ENABLED"),
            history_enabled=_bool(read("HISTORY_ENABLED"), "HISTORY_ENABLED"),
            usage_detail_days=usage_detail_days, usage_daily_days=usage_daily_days, usage_max_detail_rows=usage_max_detail_rows,
            additional_guilds=additional, guild_channel_policies=policies,
            reply_to_bot_enabled=_bool(read("REPLY_TO_BOT_ENABLED"), "REPLY_TO_BOT_ENABLED"),
            reply_context_enabled=_bool(read("REPLY_CONTEXT_ENABLED"), "REPLY_CONTEXT_ENABLED"),
            threads_enabled=_bool(read("THREADS_ENABLED"), "THREADS_ENABLED"),
            wrong_channel_hint_enabled=_bool(read("WRONG_CHANNEL_HINT_ENABLED"), "WRONG_CHANNEL_HINT_ENABLED"),
            wrong_channel_hint_cooldown_seconds=_integer(read("WRONG_CHANNEL_HINT_COOLDOWN_SECONDS"), "WRONG_CHANNEL_HINT_COOLDOWN_SECONDS", 0, 604800),
            wrong_channel_hint_cache_capacity=_integer(read("WRONG_CHANNEL_HINT_CACHE_CAPACITY"), "WRONG_CHANNEL_HINT_CACHE_CAPACITY", 1, 100000),
            wrong_channel_hint_template=_hint_template(read("WRONG_CHANNEL_HINT_TEMPLATE")),
            about_public=_bool(read("ABOUT_PUBLIC"), "ABOUT_PUBLIC"),
            history_chars=_integer(read("HISTORY_CHARS"), "HISTORY_CHARS", 1000, 90000),
            history_capacity=_integer(read("HISTORY_CAPACITY"), "HISTORY_CAPACITY", 1, 1000),
            cooldown_cache_capacity=_integer(read("COOLDOWN_CACHE_CAPACITY"), "COOLDOWN_CACHE_CAPACITY", 1, 100000),
            question_max_chars=question_max, combined_max_chars=combined_max, context_max_chars=context_max,
            attachment_max_bytes=_integer(read("ATTACHMENT_MAX_BYTES"), "ATTACHMENT_MAX_BYTES", 1, 8388608),
            attachment_max_count=_integer(read("ATTACHMENT_MAX_COUNT"), "ATTACHMENT_MAX_COUNT", 1, 2),
            attachment_max_text_chars=_integer(read("ATTACHMENT_MAX_TEXT_CHARS"), "ATTACHMENT_MAX_TEXT_CHARS", 1000, 35000),
            attachment_read_timeout_seconds=_integer(read("ATTACHMENT_READ_TIMEOUT_SECONDS"), "ATTACHMENT_READ_TIMEOUT_SECONDS", 1, 120),
            attachment_parse_concurrent=_integer(read("ATTACHMENT_PARSE_CONCURRENT"), "ATTACHMENT_PARSE_CONCURRENT", 1, 4),
            reply_chunk_units=_integer(read("REPLY_CHUNK_UNITS"), "REPLY_CHUNK_UNITS", 200, 1750),
            reply_max_parts=_integer(read("REPLY_MAX_PARTS"), "REPLY_MAX_PARTS", 1, 8),
            reply_file_max_bytes=_integer(read("REPLY_FILE_MAX_BYTES"), "REPLY_FILE_MAX_BYTES", 1024, 7340032),
            progress_update_seconds=_integer(read("PROGRESS_UPDATE_SECONDS"), "PROGRESS_UPDATE_SECONDS", 1, 30),
            progress_preview_chars=_integer(read("PROGRESS_PREVIEW_CHARS"), "PROGRESS_PREVIEW_CHARS", 0, 800),
            onemin_interactive_enabled=_bool(read("ONEMIN_INTERACTIVE_ENABLED"), "ONEMIN_INTERACTIVE_ENABLED"),
            local_tools_enabled=_bool(read("LOCAL_TOOLS_ENABLED"), "LOCAL_TOOLS_ENABLED"),
            auto_search_tool_enabled=_bool(read("AUTO_SEARCH_TOOL_ENABLED"), "AUTO_SEARCH_TOOL_ENABLED"),
            tool_max_rounds=_integer(read("TOOL_MAX_ROUNDS"), "TOOL_MAX_ROUNDS", 0, 3),
            tool_max_calls=_integer(read("TOOL_MAX_CALLS"), "TOOL_MAX_CALLS", 1, 8),
            onemin_rate_limit_per_minute=_integer(read("ONEMIN_RATE_LIMIT_PER_MINUTE"), "ONEMIN_RATE_LIMIT_PER_MINUTE", 1, 50),
            onemin_search_sites=_integer(read("ONEMIN_SEARCH_SITES"), "ONEMIN_SEARCH_SITES", 1, 5),
            onemin_search_max_words=_integer(read("ONEMIN_SEARCH_MAX_WORDS"), "ONEMIN_SEARCH_MAX_WORDS", 100, 2000),
            onemin_timeout_seconds=_integer(read("ONEMIN_TIMEOUT_SECONDS"), "ONEMIN_TIMEOUT_SECONDS", 10, 180),
            ui_locale=parse_ui_locale(read("UI_LOCALE")),
            output_locale=parse_locale(read("OUTPUT_LOCALE")),
            output_terms=parse_terms(read("OUTPUT_TERMS_JSON")),
            prose_cleanup_enabled=_bool(read("PROSE_CLEANUP_ENABLED"), "PROSE_CLEANUP_ENABLED"),
            collapse_emoji=parse_emoji(read("COLLAPSE_EMOJI_JSON"), "COLLAPSE_EMOJI_JSON"),
            remove_emoji=parse_emoji(read("REMOVE_EMOJI_JSON"), "REMOVE_EMOJI_JSON"),
            discord_table_format=_bool(read("DISCORD_TABLE_FORMAT"), "DISCORD_TABLE_FORMAT"),
            onemin_model_check_enabled=_bool(read("ONEMIN_MODEL_CHECK_ENABLED"), "ONEMIN_MODEL_CHECK_ENABLED"),
            url_read_enabled=_bool(read("URL_READ_ENABLED"), "URL_READ_ENABLED"),
            url_read_max_links=_integer(read("URL_READ_MAX_LINKS"), "URL_READ_MAX_LINKS", 1, 8),
            native_media_types=_native_media_types(read("NATIVE_MEDIA_TYPES"), provider),
            native_media_max_total_bytes=_integer(read("NATIVE_MEDIA_MAX_TOTAL_BYTES"), "NATIVE_MEDIA_MAX_TOTAL_BYTES", 1, MAX_NATIVE_TOTAL_BYTES),
        )

    def public_description(self) -> str:
        return f"{self.bot_name} · {self.provider} / {self.model}"
