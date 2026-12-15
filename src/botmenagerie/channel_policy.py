"""Explicit per-guild channel policy. Legacy routes stay single-channel by default."""
from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class GuildRoute:
    guild_id: int
    channel_id: int
    allow_members: bool = True
    allowed_role_id: int = 0


@dataclass(frozen=True)
class ChannelPolicy:
    guild_id: int
    mode: str
    channel_ids: tuple[int, ...]


def _id(value):
    return type(value) is int and 0 < value < 2**64


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _entries(raw):
    if len(raw) > 16384:
        raise ValueError('too long')
    entries = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(entries, list) or len(entries) > 32:
        raise ValueError('expected at most 32 entries')
    return entries


def parse_additional_guilds(raw, existing):
    seen = set(existing)
    routes = []
    try:
        for entry in _entries(raw):
            if not isinstance(entry, dict) or set(entry) - {'guild_id', 'channel_id', 'allow_members', 'allowed_role_id'}:
                raise ValueError('invalid route')
            gid, cid = entry.get('guild_id'), entry.get('channel_id')
            members, role = entry.get('allow_members', True), entry.get('allowed_role_id', 0)
            if not (_id(gid) and _id(cid)) or gid in seen or type(members) is not bool or type(role) is not int or not 0 <= role < 2**64:
                raise ValueError('invalid route')
            seen.add(gid)
            routes.append(GuildRoute(gid, cid, members, role))
        return tuple(routes)
    except (ValueError, TypeError, RecursionError):
        raise ValueError('ADDITIONAL_GUILDS_JSON requires unique guild routes with integer IDs and boolean access settings') from None


def parse_policies(raw, configured_guilds):
    configured = set(configured_guilds)
    seen = set()
    policies = []
    try:
        for entry in _entries(raw):
            if not isinstance(entry, dict) or set(entry) - {'guild_id', 'mode', 'channel_ids'}:
                raise ValueError('invalid policy')
            gid, mode, ids = entry.get('guild_id'), entry.get('mode'), entry.get('channel_ids', [])
            if not _id(gid) or gid not in configured or gid in seen or mode not in ('allowlist', 'all', 'denylist'):
                raise ValueError('invalid guild or mode')
            if not isinstance(ids, list) or len(ids) > 256 or any(not _id(x) for x in ids) or len(ids) != len(set(ids)):
                raise ValueError('invalid channel IDs')
            if (mode == 'allowlist' and not ids) or (mode == 'all' and ids):
                raise ValueError('invalid channel list for mode')
            seen.add(gid)
            policies.append(ChannelPolicy(gid, mode, tuple(ids)))
        return tuple(policies)
    except (ValueError, TypeError, RecursionError):
        raise ValueError('GUILD_CHANNEL_POLICIES_JSON requires unique policies for configured guilds; use allowlist, all or denylist with valid channel IDs') from None


def policy_for(policies, guild_id):
    return next((p for p in policies if p.guild_id == guild_id), None)


def member_allowed(route, owner_id, user_id, roles):
    return user_id == owner_id or (route.allow_members and (not route.allowed_role_id or route.allowed_role_id in roles))


def channel_allowed(route, policy, actual_id, parent_id=None):
    if not route or not _id(actual_id) or (parent_id is not None and (not _id(parent_id) or parent_id == actual_id)):
        return False
    effective = actual_id if parent_id is None else parent_id
    if policy is None:
        return bool(route.channel_id and route.channel_id == effective)
    if policy.guild_id != route.guild_id:
        return False
    if policy.mode == 'all':
        return True
    if policy.mode == 'allowlist':
        return effective in policy.channel_ids
    if policy.mode == 'denylist':
        return effective not in policy.channel_ids and actual_id not in policy.channel_ids
    return False


def hint_target(route, policy, actual_id, parent_id=None):
    # A blacklist is silent: no public redirect and no advertised destination.
    if not route or not _id(actual_id) or (policy is not None and policy.guild_id != route.guild_id):
        return None
    if policy is None:
        return route.channel_id if route.channel_id and route.channel_id != actual_id else None
    if policy.mode != 'allowlist' or channel_allowed(route, policy, actual_id, parent_id):
        return None
    return route.channel_id if route.channel_id in policy.channel_ids else policy.channel_ids[0]


def native_channel_allowed(channel, guild_id, channel_id, actor):
    """Expanded ordinary-channel access requires cached SDK visibility/send rights."""
    try:
        if channel.id != channel_id or channel.guild.id != guild_id or channel.guild.me is None:
            return False
        for member in (actor, channel.guild.me):
            perms = channel.permissions_for(member)
            if not (perms.view_channel and perms.send_messages):
                return False
        return True
    except Exception:
        return False

# Canonical registry: one complete object per guild. Keep the original single
# route semantics (including hints and native permission checks) on migration.
def parse_guilds(raw):
    try:
        if len(raw) > 65536:
            raise ValueError
        entries = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(entries, list) or len(entries) > 34:
            raise ValueError
        routes, policies, seen = [], [], set()
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) - {'guild_id', 'mode', 'channel_ids', 'channel_id', 'allow_members', 'allowed_role_id'}:
                raise ValueError
            gid = entry.get('guild_id')
            mode = entry.get('mode', 'single')
            ids = entry.get('channel_ids', [])
            members = entry.get('allow_members', True)
            role = entry.get('allowed_role_id', 0)
            if not _id(gid) or gid in seen or type(members) is not bool or type(role) is not int or not 0 <= role < 2**64:
                raise ValueError
            if mode not in ('single', 'allowlist', 'all', 'denylist') or not isinstance(ids, list) or len(ids) > 256 or any(not _id(x) for x in ids) or len(ids) != len(set(ids)):
                raise ValueError
            if (mode == 'single' and len(ids) != 1) or (mode == 'allowlist' and not ids) or (mode == 'all' and ids):
                raise ValueError
            anchor = entry.get('channel_id', ids[0] if mode in ('single', 'allowlist') else 0)
            if type(anchor) is not int or not 0 <= anchor < 2**64 or (mode == 'single' and anchor != ids[0]):
                raise ValueError
            routes.append(GuildRoute(gid, anchor, members, role))
            if mode != 'single':
                policies.append(ChannelPolicy(gid, mode, tuple(ids)))
            seen.add(gid)
        return tuple(routes), tuple(policies)
    except (ValueError, TypeError, RecursionError):
        raise ValueError('GUILDS_JSON must contain unique guild objects with valid IDs, access settings and channel modes') from None


def serialize_guilds(routes, policies):
    entries = []
    for route in routes:
        policy = policy_for(policies, route.guild_id)
        entry = dict(guild_id=route.guild_id, allow_members=route.allow_members,
                     allowed_role_id=route.allowed_role_id,
                     mode=policy.mode if policy else 'single',
                     channel_ids=list(policy.channel_ids) if policy else [route.channel_id])
        # Retain the old hint anchor exactly, even for a policy that does not use it.
        if policy and route.channel_id != (entry['channel_ids'][0] if policy.mode == 'allowlist' else 0):
            entry['channel_id'] = route.channel_id
        entries.append(entry)
    result = json.dumps(entries, separators=(',', ':'))
    parsed_routes, parsed_policies = parse_guilds(result)
    if parsed_routes != tuple(routes) or set(parsed_policies) != set(policies):
        raise ValueError('Guild migration equivalence check failed')
    return result
