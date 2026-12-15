"""Offline migration to GUILDS_JSON. No secrets or guild IDs printed."""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path

if __package__:
    from .channel_policy import GuildRoute, parse_guilds, parse_additional_guilds, parse_policies, serialize_guilds
else:
    from channel_policy import GuildRoute, parse_guilds, parse_additional_guilds, parse_policies, serialize_guilds

LEGACY = frozenset({'DISCORD_GUILD_ID', 'DISCORD_CHANNEL_ID', 'ALLOW_MEMBERS', 'ALLOWED_ROLE_ID',
                    'LAB_ALLOW_MEMBERS', 'LAB_ALLOWED_ROLE_ID', 'CLASS_GUILD_ID', 'CLASS_CHANNEL_ID',
                    'CLASS_ENABLED', 'ADDITIONAL_GUILDS_JSON', 'GUILD_CHANNEL_POLICIES_JSON'})
ROUTE_KEYS = LEGACY | {'GUILDS_JSON'}
ASSIGNMENT = re.compile(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$')


def _value(raw):
    raw = raw.strip()
    if raw.startswith("'"):
        match = re.fullmatch(r"'([^']*)'\s*(?:#.*)?", raw)
        if not match:
            raise ValueError('Unsupported quoted routing setting')
        return match[1]
    if raw.startswith('"'):
        try:
            value, end = json.JSONDecoder().raw_decode(raw)
            if not isinstance(value, str) or not re.fullmatch(r'\s*(?:#.*)?', raw[end:]):
                raise ValueError
            return value
        except ValueError:
            raise ValueError('Unsupported quoted routing setting') from None
    return re.split(r'\s+#', raw, maxsplit=1)[0].strip()


def effective_routes(values, profile):
    """Mirror the existing per-profile defaults; never widen access."""
    if profile not in ('mena', 'lab-class'):
        raise ValueError('Unknown migration profile')
    def read(key, default=''):
        value = values.get(key, default)
        return value.strip() if profile == 'mena' else value
    def number(key, default='0', minimum=0):
        try:
            result = int(read(key, default))
        except (ValueError, TypeError):
            raise ValueError('Invalid legacy routing ID') from None
        if not minimum <= result < 2**64:
            raise ValueError('Invalid legacy routing ID')
        return result
    def boolean(key, default='true'):
        value = read(key, default).lower()
        if profile == 'lab-class':
            if value not in ('true', 'false'):
                raise ValueError('Invalid legacy access switch')
            return value == 'true'
        if value in ('true', '1', 'yes', 'on'):
            return True
        if value in ('false', '0', 'no', 'off'):
            return False
        raise ValueError('Invalid legacy access switch')
    routes, policies = parse_guilds(read('GUILDS_JSON', '[]'))
    if routes:
        return routes, policies
    gid, cid = number('DISCORD_GUILD_ID', minimum=1), number('DISCORD_CHANNEL_ID', minimum=1)
    if profile == 'lab-class':
        routes = [GuildRoute(gid, cid, boolean('LAB_ALLOW_MEMBERS'), number('LAB_ALLOWED_ROLE_ID'))]
        cg, cc = number('CLASS_GUILD_ID'), number('CLASS_CHANNEL_ID')
        opened = read('CLASS_ENABLED', 'false').lower() == 'true'
        if bool(cg) != bool(cc) or cg == gid or (opened and not cg):
            raise ValueError('Invalid legacy secondary guild')
        if cg:
            routes.append(GuildRoute(cg, cc, opened, number('ALLOWED_ROLE_ID')))
    else:
        routes = [GuildRoute(gid, cid, boolean('ALLOW_MEMBERS'), number('ALLOWED_ROLE_ID'))]
    routes.extend(parse_additional_guilds(read('ADDITIONAL_GUILDS_JSON', '[]'), [r.guild_id for r in routes]))
    policies = parse_policies(read('GUILD_CHANNEL_POLICIES_JSON', '[]'), [r.guild_id for r in routes])
    return tuple(routes), policies


def migrate_text(text, profile):
    # Refuse multiline, duplicate or expansion syntax; moving a referenced key
    # could alter a different setting. Keep all unrelated assignments byte-for-byte.
    if '\x00' in text or len(text) > 1_000_000:
        raise ValueError('Invalid environment file')
    if '\r' in text.replace('\r\n', '') or ('\r\n' in text and '\n' in text.replace('\r\n', '')):
        raise ValueError('Mixed newline format; no changes made')
    newline = '\r\n' if '\r\n' in text else '\n'
    values, seen, output = {}, set(), []
    insertion = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            output.append(line)
            continue
        match = ASSIGNMENT.fullmatch(line)
        if not match:
            raise ValueError('Unsupported .env syntax; no changes made')
        key, raw = match.groups()
        if key in seen or '$' in raw:
            raise ValueError('Duplicate or expanded .env setting; no changes made')
        seen.add(key)
        # Check quoted assignments for unsupported multiline constructs without
        # interpreting unrelated secret values or logging them.
        if raw.startswith("'") and not re.fullmatch(r"'(?:[^'\\]|\\.)*'\s*(?:#.*)?", raw):
            raise ValueError('Unsupported multiline .env setting')
        if raw.startswith('"') and not re.fullmatch(r'"(?:[^"\\]|\\.)*"\s*(?:#.*)?', raw):
            raise ValueError('Unsupported multiline .env setting')
        if key in ROUTE_KEYS:
            if insertion is None:
                insertion = len(output)
            values[key] = _value(raw)
        else:
            output.append(line)
    routes, policies = effective_routes(values, profile)
    canonical = serialize_guilds(routes, policies)
    output.insert(insertion if insertion is not None else len(output), "GUILDS_JSON='" + canonical + "'")
    return newline.join(output) + newline, len(routes)


def _private_file(directory, prefix, payload):
    fd, name = tempfile.mkstemp(prefix=prefix, dir=directory)
    path = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            if hasattr(os, 'fchmod'):
                os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        return path
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def migrate_file(path, profile, *, apply=False):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
        raise ValueError('Expected regular .env file')
    original = path.read_bytes()
    try:
        text = original.decode('utf-8-sig')
    except UnicodeError:
        raise ValueError('Expected UTF-8 .env; no changes made') from None
    # File migration must not disagree with dotenv's inherited environment.
    if any(key in os.environ for key in ROUTE_KEYS):
        raise ValueError('Routing variables are already set in the process environment; no changes made')
    changed, count = migrate_text(text, profile)
    payload = (b'\xef\xbb\xbf' if original.startswith(b'\xef\xbb\xbf') else b'') + changed.encode('utf-8')
    if original == payload or not apply:
        return original != payload, count, None
    backup = _private_file(path.parent, '.env.guild-backup-', original)
    pending = _private_file(path.parent, '.env.guild-pending-', payload)
    try:
        if path.is_symlink() or path.read_bytes() != original:
            raise ValueError('Environment changed during migration; no replacement made')
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)
    return True, count, backup


def main(argv=None, *, default_profile='mena'):
    parser = argparse.ArgumentParser(description='Migrate guild settings without changing effective access')
    parser.add_argument('--env', type=Path, default=Path.cwd()/'.env')
    parser.add_argument('--profile', choices=('mena', 'lab-class'), default=default_profile)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args(argv)
    try:
        changed, count, backup = migrate_file(args.env, args.profile, apply=args.apply)
    except (ValueError, OSError, UnicodeError) as exc:
        parser.error(str(exc) if isinstance(exc, ValueError) else 'Unable to read or replace .env safely')
    if backup:
        print(f'GUILD MIGRATION PASS ({count} guilds); private backup: {backup.name}')
    elif changed:
        print(f'GUILD MIGRATION PREVIEW PASS ({count} guilds); no changes made')
    else:
        print(f'GUILD MIGRATION PASS ({count} guilds); already canonical')


if __name__ == '__main__':
    main()
