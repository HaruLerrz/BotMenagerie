"""Describe the selected file and in-memory edits only, without starting a provider."""
from __future__ import annotations

import re

from .setup_i18n import GUILD_REPAIR, field_help
from .setup_model import FieldError, SetupError


ROUTES = frozenset({
    'DISCORD_GUILD_ID', 'DISCORD_CHANNEL_ID', 'CLASS_GUILD_ID', 'CLASS_CHANNEL_ID',
    'ADDITIONAL_GUILDS_JSON', 'GUILD_CHANNEL_POLICIES_JSON',
})
_FEATURES = ('SEARCH_ENABLED', 'ATTACHMENTS_ENABLED', 'YOUTUBE_ENABLED', 'URL_READ_ENABLED')


def _depends_on(key):
    if key in _FEATURES:
        yield 'EXTRA_ENABLED'
    if key.startswith('ATTACHMENT_') or key.startswith('NATIVE_MEDIA_'):
        yield 'EXTRA_ENABLED'
        yield 'ATTACHMENTS_ENABLED'
    if key == 'URL_READ_MAX_LINKS':
        yield 'EXTRA_ENABLED'
        yield 'URL_READ_ENABLED'
    if key == 'REPLY_TO_BOT_ENABLED':
        yield 'MESSAGE_CONTENT_INTENT'
    for prefix, switch in (('HISTORY_', 'HISTORY_ENABLED'),
                           ('WRONG_CHANNEL_HINT_', 'WRONG_CHANNEL_HINT_ENABLED')):
        if key.startswith(prefix) and key != switch:
            yield switch
    if key in ('LOCAL_TOOLS_ENABLED', 'AUTO_SEARCH_TOOL_ENABLED', 'TOOL_MAX_ROUNDS', 'TOOL_MAX_CALLS'):
        yield 'ONEMIN_INTERACTIVE_ENABLED'
    if key == 'AUTO_SEARCH_TOOL_ENABLED' or key.startswith('ONEMIN_SEARCH_'):
        yield 'EXTRA_ENABLED'
        yield 'SEARCH_ENABLED'


def describe(session, key, locale, draft):
    """Keep origin separate from conditions. Never interpolate an operator value."""
    def tr(zh, en):
        return en if locale == 'en' else zh

    def read(k):
        return (draft[k] if k in draft else session.value(k)).strip()

    values = session.document.values()
    if key in draft and draft[key] != session.initial_value(key):
        origin = tr('未儲存', 'unsaved')
    elif session.original is None:
        origin = tr('範本', 'template')
    elif key in values:
        origin = tr('檔案明設', 'file')
    elif key in session.defaults:
        origin = tr('使用預設', 'using default')
    else:
        origin = tr('檔案未設', 'absent from file')
    if not session.profile.mena_defaults:
        return origin

    from .config import ENDPOINT_REQUIRED, KEY_OPTIONAL, PRESET_URLS
    result = [origin]
    raw = read(key)
    provider = read('PROVIDER').lower()
    required = {'DISCORD_TOKEN', 'MODEL', 'OWNER_USER_ID', 'GUILDS_JSON'}
    if provider not in KEY_OPTIONAL:
        required.add('API_KEY')
    if provider in ENDPOINT_REQUIRED:
        required.add('BASE_URL')
    if provider == 'vertex':
        required.add('GOOGLE_CLOUD_PROJECT')
    if provider == 'bedrock':
        required.add('AWS_REGION')
    if key == 'GUILDS_JSON' and re.fullmatch(r'\[\s*\]', raw) and ROUTES.intersection(values):
        result.append(tr('另有分列路由，請先核對', 'check separate routing fields'))
    elif key in required and (not raw or raw.startswith('replace_')
                              or (key == 'OWNER_USER_ID' and raw == '0')
                              or (key == 'GUILDS_JSON' and re.fullmatch(r'\[\s*\]', raw))):
        result.append(tr('必填缺漏', 'required value missing'))
    elif not raw and session.defaults.get(key):
        result.append(tr('空白無效', 'invalid empty value'))
    elif key == 'BASE_URL' and not raw and provider in PRESET_URLS:
        result.append(tr('依服務商預設 ', 'provider default ') + PRESET_URLS[provider])
    elif key == 'INSTALL_EXTRAS':
        result.append(tr('僅 Docker 建置時使用', 'Docker build only'))
    elif not raw:
        result.append(tr('選填', 'optional'))

    for switch in _depends_on(key):
        if read(switch).lower() not in ('true', 'yes', '1', 'on'):
            result.append(tr('停用，需開啟 ', 'inactive, enable ') + switch)
    if (key.startswith('ONEMIN_') or key in ('LOCAL_TOOLS_ENABLED', 'AUTO_SEARCH_TOOL_ENABLED',
                                             'TOOL_MAX_ROUNDS', 'TOOL_MAX_CALLS')) and provider != 'onemin':
        result.append(tr('僅適用於 1min.AI', '1min.AI only'))
    elif key.startswith('GOOGLE_CLOUD_') and provider != 'vertex':
        result.append(tr('僅適用於 Vertex AI', 'Vertex AI only'))
    elif key == 'AWS_REGION' and provider != 'bedrock':
        result.append(tr('僅適用於 Bedrock', 'Bedrock only'))
    elif key == 'NATIVE_MEDIA_MAX_TOTAL_BYTES' and not read('NATIVE_MEDIA_TYPES'):
        result.append(tr('未選原生媒體格式', 'no native formats selected'))
    if key in ('LOCAL_TOOLS_ENABLED', 'AUTO_SEARCH_TOOL_ENABLED', 'TOOL_MAX_CALLS') and read('TOOL_MAX_ROUNDS') == '0':
        result.append(tr('停用，需 TOOL_MAX_ROUNDS > 0', 'inactive, requires TOOL_MAX_ROUNDS > 0'))
    return ' · '.join(result)


def validation_error(fields, exc):
    """Map known runtime validation errors to fixed hints. Never forward raw errors."""
    fallback = SetupError('Configuration validation failed; check required fields and runtime dependencies')
    match = re.match(r'(?:Invalid )?([A-Z][A-Z0-9_]*)(?: |$)', str(exc))
    if not match or match[1] not in fields:
        return fallback
    key = match[1]
    field = fields[key]
    limits = re.fullmatch(r'[A-Z_]+ out of range \(([0-9]+\.\.[0-9]+)\)', str(exc))
    if limits:
        hint = ('請填整數 ' + limits[1], 'Enter an integer in ' + limits[1])
    elif field.kind == 'boolean':
        hint = ('請選 true 或 false。', 'Choose true or false.')
    elif key == 'GUILDS_JSON' and str(exc) != 'GUILDS_JSON must configure an authorized guild':
        # An empty valid list can open the editor. A malformed one cannot.
        hint = GUILD_REPAIR
    elif key == 'PROMPT_FILE':
        hint = ('請選可讀取且非空的 UTF-8 檔，限 64 KiB。', 'Select a readable nonempty UTF-8 file up to 64 KiB.')
    elif key == 'DATA_DIR':
        hint = ('請填寫資料目錄。', 'Enter a data directory.')
    elif key == 'OWNER_USER_ID':
        hint = ('請填正整數擁有者 ID。', 'Enter a positive owner ID.')
    elif key in ('MODEL', 'DISCORD_TOKEN', 'API_KEY'):
        hint = ('請填入有效值，不能使用範例或遮罩。', 'Provide a value without a mask or placeholder.')
    else:
        hint = ('請檢查此欄。' + field_help(field), 'Check this field. ' + field_help(field, 'en'))
    return FieldError(key, hint)
