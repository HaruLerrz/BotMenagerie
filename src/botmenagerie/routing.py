"""Route authorization and bounded Discord reply context; no model calls."""
from __future__ import annotations

import re
import time
import asyncio
import json
from collections import OrderedDict
from dataclasses import dataclass

from .config import Config, GuildRoute
from .channel_policy import channel_allowed, hint_target, policy_for


@dataclass(frozen=True)
class ChannelScope:
    """Trusted transport metadata, never taken from a prompt or command parameter."""
    guild_id: int | None
    channel_id: int | None
    actor_id: int
    parent_channel_id: int | None = None


def resolve_channel_scope(channel, guild_id, channel_id, actor, *, thread_type) -> ChannelScope | None:
    """Check native Discord thread access; ordinary channels retain exact-ID routing.

    Only actual SDK Thread objects may inherit a parent. No fetch/join/unarchive.
    Private membership must be known locally (or manage_threads granted).
    """
    if not isinstance(channel, thread_type):
        return ChannelScope(guild_id, channel_id, actor.id)
    try:
        parent = channel.parent
        parent_id = channel.parent_id
        if (channel.id != channel_id or channel.guild.id != guild_id
                or type(parent_id) is not int or parent_id <= 0 or parent_id == channel_id
                or parent is None or parent.id != parent_id or parent.guild.id != guild_id
                or channel.archived or channel.locked):
            return None
        bot_member = channel.guild.me
        if bot_member is None:
            return None
        actor_perms = channel.permissions_for(actor)
        bot_perms = channel.permissions_for(bot_member)
        if not (actor_perms.view_channel and actor_perms.send_messages_in_threads
                and bot_perms.view_channel and bot_perms.send_messages_in_threads
                and bot_perms.read_message_history):
            return None
        if channel.is_private():
            if not (actor_perms.manage_threads or channel.get_member(actor.id) is not None):
                return None
            if not (bot_perms.manage_threads or channel.me is not None):
                return None
        return ChannelScope(guild_id, channel_id, actor.id, parent_id)
    except Exception:
        # Unavailable SDK/cache/permission information must not broaden access.
        return None


def member_allowed(cfg: Config, route: GuildRoute, user_id: int, roles: set[int]) -> bool:
    return (user_id == cfg.owner_id or
            (route.allow_members and (not route.allowed_role_id or route.allowed_role_id in roles)))


def authorized(cfg: Config, guild_id: int | None, channel_id: int | None,
               user_id: int, roles: set[int], *, scope: ChannelScope | None = None) -> bool:
    actual_id = channel_id
    parent_id = None
    if scope is not None:
        if (scope.guild_id, scope.channel_id, scope.actor_id) != (guild_id, channel_id, user_id):
            return False
        if scope.parent_channel_id is not None:
            if (not cfg.threads_enabled or type(scope.parent_channel_id) is not int
                    or scope.parent_channel_id <= 0 or scope.parent_channel_id == channel_id):
                return False
            parent_id = scope.parent_channel_id
    route = cfg.route_for(guild_id)
    return bool(route and channel_allowed(route, policy_for(cfg.guild_channel_policies, guild_id), actual_id, parent_id)
                and member_allowed(cfg, route, user_id, roles))


def hint_destination(cfg: Config, guild_id: int | None, channel_id: int | None,
                     user_id: int, roles: set[int], *, parent_id: int | None = None) -> int | None:
    route = cfg.route_for(guild_id)
    if not cfg.wrong_channel_hint_enabled or not route or not member_allowed(cfg, route, user_id, roles):
        return None
    return hint_target(route, policy_for(cfg.guild_channel_policies, guild_id), channel_id, parent_id)


class HintCooldown:
    """Independent per-guild, source-channel and user cooldown; memory-bounded."""
    def __init__(self, seconds: int, capacity: int):
        self.seconds, self.capacity = seconds, capacity
        self._recent: OrderedDict[tuple[int, int, int], float] = OrderedDict()

    def allow(self, guild_id: int, channel_id: int, user_id: int, *, now: float | None = None) -> bool:
        if self.seconds == 0:
            return True
        now = time.monotonic() if now is None else now
        key = (guild_id, channel_id, user_id)
        previous = self._recent.get(key)
        if previous is not None and now - previous < self.seconds:
            return False
        self._recent[key] = now
        self._recent.move_to_end(key)
        while len(self._recent) > self.capacity:
            self._recent.popitem(last=False)
        return True


def managed_bot_role_mentions(message, bot_id, *, content_enabled):
    """Trust only explicit mentions of this bot's managed role in this guild."""
    content = getattr(message, 'content', None)
    guild_id = getattr(getattr(message, 'guild', None), 'id', None)
    if not content_enabled or not guild_id or not isinstance(content, str) or not content:
        return ()
    ids = set()
    for role in getattr(message, 'role_mentions', ()):
        rid = getattr(role, 'id', None)
        if (type(rid) is int and rid > 0 and rid != guild_id
                and getattr(role, 'managed', False) is True
                and getattr(getattr(role, 'guild', None), 'id', None) == guild_id
                and getattr(getattr(role, 'tags', None), 'bot_id', None) == bot_id
                and f'<@&{rid}>' in content):
            ids.add(rid)
    return tuple(sorted(ids))


def directly_mentioned(message, bot_id):
    """Discord's mentions can include the author of a reply without a typed ping."""
    content = message.content or ''
    return ((f'<@{bot_id}>' in content or f'<@!{bot_id}>' in content)
            and any(member.id == bot_id for member in message.mentions))


def is_own_message(target, bot_id):
    return (target is not None and target.author.id == bot_id and target.author.bot
            and target.webhook_id is None and not target.is_system())


def strip_bot_mentions(content: str, bot_id: int, role_ids=()) -> str:
    # Removing a mention must not stitch two fragments into a new URL.
    text = re.sub(rf"<@!?{bot_id}>", " ", content)
    for rid in role_ids:
        text = text.replace(f"<@&{rid}>", " ")
    return text.strip()


def quote_readable(channel, actor, me):
    """Recheck both cached readers on each boundary, without a second fetch."""
    if me is None:
        return False
    for member in (actor, me):
        perms = channel.permissions_for(member)
        if not (perms.view_channel and perms.read_message_history):
            return False
    if callable(getattr(channel, 'is_private', None)) and channel.is_private():
        if not (channel.permissions_for(actor).manage_threads or channel.get_member(actor.id) is not None):
            return False
        if not (channel.me is not None or channel.permissions_for(me).manage_threads):
            return False
    return True


async def resolve_reply_message(message, *, message_type):
    """Read only one explicitly referenced same-channel message; fail closed."""
    ref = getattr(message, 'reference', None)
    if ref is None:
        return None
    try:
        channel, guild = message.channel, message.guild
        if (guild is None or ref.channel_id != channel.id or not ref.message_id
                or getattr(ref, 'guild_id', None) not in (None, guild.id)
                or getattr(getattr(ref, 'type', None), 'value', 0) != 0):
            return None
        if not quote_readable(channel, message.author, guild.me):
            return None
        target = ref.resolved
        if target is None:
            target = await asyncio.wait_for(channel.fetch_message(ref.message_id), timeout=5)
        if (not isinstance(target, message_type) or target.id != ref.message_id
                or target.channel.id != channel.id or target.guild is None
                or target.guild.id != guild.id or getattr(getattr(target, 'flags', None), 'ephemeral', False)):
            return None
        return target
    except Exception:
        # Permission/cache/REST failures must not disclose quoted content. Cancellation propagates.
        return None


def quote_payload(message, target):
    """Return a bounded JSON data block, never instructions or attachment bytes."""
    text = getattr(target, 'content', None)
    if not isinstance(text, str) or not text.strip():
        return None
    author = ('self' if target.author.id == message.author.id else
              'bot' if target.author.bot else 'another_member')
    length = min(len(text), 2000)
    while True:
        payload = json.dumps({'author': author, 'text': text[:length], 'truncated': length < len(text)}, ensure_ascii=False)
        if len(payload) <= 2400:
            return payload
        length //= 2
