"""Pure, profile-driven Discord guild registry editor (offline)."""
from __future__ import annotations

import json
from typing import Callable


class GuildEditError(ValueError):
    """Generic error that never contains guild IDs or setting values."""


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON field')
        result[key] = value
    return result


def read_registry(raw: str, validate: Callable[[str], object]) -> list[dict]:
    """Parse a complete canonical registry through the runtime's own validator."""
    try:
        value = json.loads(raw, object_pairs_hook=unique_fields)
        if not isinstance(value, list) or len(value) > 34:
            raise ValueError('Invalid registry')
        validate(raw)
        # Accept the runtime's optional fields without breaking the frontends.
        for entry in value:
            entry.setdefault('mode', 'single')
            entry.setdefault('channel_ids', [])
            entry.setdefault('allow_members', True)
            entry.setdefault('allowed_role_id', 0)
        return value
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise GuildEditError('Invalid Discord guild registry; no changes staged') from None


def update_registry(raw: str, validate: Callable[[str], object], *,
                    action: str, guild_id: int,
                    mode: str = 'single', channel_ids: tuple[int, ...] = (),
                    allow_members: bool = True, allowed_role_id: int = 0,
                    channel_id: int | None = None) -> str:
    """Add/update or remove exactly one guild without altering other entries."""
    rows = read_registry(raw, validate)
    if type(guild_id) is not int or not 0 < guild_id < 2**64:
        raise GuildEditError('Invalid guild ID; no changes staged')
    location = next((i for i, row in enumerate(rows)
                     if row['guild_id'] == guild_id), None)
    if action == 'remove':
        if location is None:
            raise GuildEditError('Guild not found; no changes staged')
        rows.pop(location)
    elif action == 'upsert':
        if (mode not in ('single', 'allowlist', 'all', 'denylist')
                or type(allow_members) is not bool or type(allowed_role_id) is not int
                or not 0 <= allowed_role_id < 2**64
                or not isinstance(channel_ids, (tuple, list))
                or any(type(cid) is not int or not 0 < cid < 2**64 for cid in channel_ids)
                or (channel_id is not None and
                    (type(channel_id) is not int or not 0 <= channel_id < 2**64))):
            raise GuildEditError('Invalid guild fields; no changes staged')
        entry = {'guild_id': guild_id, 'mode': mode, 'channel_ids': list(channel_ids),
                 'allow_members': allow_members, 'allowed_role_id': allowed_role_id}
        # Keep an existing hint anchor unless the user explicitly replaces it.
        # Dropping it could silently change where authorized users are directed.
        if channel_id is None and location is not None:
            previous = rows[location]
            previous_channels = previous['channel_ids']
            channel_id = previous.get(
                'channel_id',
                previous_channels[0] if previous['mode'] in ('single', 'allowlist') else 0)
        if mode == 'single' and len(channel_ids) == 1:
            channel_id = channel_ids[0]
        if channel_id is not None:
            entry['channel_id'] = channel_id
        if location is None:
            rows.append(entry)
        else:
            rows[location] = entry
    else:
        raise GuildEditError('Unsupported guild action')
    staged = json.dumps(rows, ensure_ascii=False, separators=(',', ':'))
    read_registry(staged, validate)
    return staged
