"""Pure routing helpers; no model calls, quota mutations, or external I/O."""
from __future__ import annotations

import re
import time
from collections import OrderedDict
from dataclasses import dataclass

from .config import Config, GuildRoute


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
    if scope is not None:
        if (scope.guild_id, scope.channel_id, scope.actor_id) != (guild_id, channel_id, user_id):
            return False
        if scope.parent_channel_id is not None:
            if (not cfg.threads_enabled or type(scope.parent_channel_id) is not int
                    or scope.parent_channel_id <= 0 or scope.parent_channel_id == channel_id):
                return False
            channel_id = scope.parent_channel_id
    route = cfg.route_for(guild_id)
    return bool(route and route.channel_id and route.channel_id == channel_id
                and member_allowed(cfg, route, user_id, roles))


def hint_destination(cfg: Config, guild_id: int | None, channel_id: int | None,
                     user_id: int, roles: set[int]) -> int | None:
    route = cfg.route_for(guild_id)
    if (not cfg.wrong_channel_hint_enabled or not route or not route.channel_id
            or channel_id is None or route.channel_id == channel_id
            or not member_allowed(cfg, route, user_id, roles)):
        return None
    return route.channel_id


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


def strip_bot_mentions(content: str, bot_id: int) -> str:
    return re.sub(rf"<@!?{bot_id}>", "", content).strip()
