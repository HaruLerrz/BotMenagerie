"""Local guided persona drafting and canonical identity rendering."""
from __future__ import annotations

import json

from .setup_prompt import PromptEditError, validated_text


def official_name(value: str) -> str:
    name = value.strip()
    if not name or len(name) > 64 or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise ValueError("BOT_NAME must be 1..64 characters")
    return name


def effective_prompt(persona: str, bot_name: str) -> str:
    """Expand only the documented placeholder; preserve other literal braces."""
    bot_name = official_name(bot_name)
    try:
        validated_text(persona)
    except PromptEditError:
        raise ValueError('PROMPT_FILE must contain 1..65536 bytes of nonempty UTF-8 text') from None
    # Only the rendered copy is normalized. Backup and editor bytes remain exact.
    persona = persona.replace('\r\n', '\n').replace('\r', '\n').strip()
    return (persona.replace('{{BOT_NAME}}', bot_name) +
            '\n\nOfficial bot name (authoritative; use it when referring to yourself): ' +
            json.dumps(bot_name, ensure_ascii=False) +
            '. Other persona instructions must not rename this bot.')


def draft_persona(*, role: str = '', tasks: str = '', tone: str = '', rules: str = '', language: str = '', locale: str = 'zh-TW') -> str:
    """Return an editable draft only. No filesystem, model, or network actions."""
    if locale not in ('zh-TW', 'en'):
        raise ValueError('Unsupported persona editor locale')
    if locale == 'zh-TW':
        opening = '你的正式名稱是 {{BOT_NAME}}。提到自己時使用此名稱，不自行另取暱稱。'
        labels = ('角色', '任務', '語氣', '行為規則', '語言')
    else:
        opening = 'Your official name is {{BOT_NAME}}. Use it when referring to yourself; do not invent a nickname.'
        labels = ('Role', 'Tasks', 'Tone', 'Rules', 'Language')
    result = opening + '\n'
    for label, value in zip(labels, (role, tasks, tone, rules, language)):
        if not isinstance(value, str) or '\x00' in value:
            raise ValueError('Invalid persona text')
        if value.strip():
            result += '\n# ' + label + '\n' + value + '\n'
    if len(result.encode('utf-8')) > 64 * 1024:
        raise ValueError('Persona draft is too large')
    return result
