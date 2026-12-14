"""Pure routing helpers; no model calls, quota mutations, or external I/O."""
from __future__ import annotations

import re
import time
from collections import OrderedDict

from .config import Config, GuildRoute


def member_allowed(cfg: Config, route: GuildRoute, user_id: int, roles: set[int]) -> bool:
    return (user_id == cfg.owner_id or
            (route.allow_members and (not route.allowed_role_id or route.allowed_role_id in roles)))


def authorized(cfg: Config, guild_id: int | None, channel_id: int | None,
               user_id: int, roles: set[int]) -> bool:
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
