import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# Same regression suite runs in both repositories.
try:
    from botmenagerie.channel_policy import GuildRoute, parse_guilds, serialize_guilds, channel_allowed, member_allowed, policy_for, hint_target
    from botmenagerie.guild_migration import migrate_text, migrate_file, effective_routes, ROUTE_KEYS
except ModuleNotFoundError as exc:
    if exc.name != 'botmenagerie':
        raise
    from channel_policy import GuildRoute, parse_guilds, serialize_guilds, channel_allowed, member_allowed, policy_for, hint_target
    from guild_migration import migrate_text, migrate_file, effective_routes, ROUTE_KEYS


class GuildRegistryTests(unittest.TestCase):
    def test_canonical_modes_independently(self):
        routes, policies = parse_guilds('[{"guild_id":1,"mode":"all"},{"guild_id":2,"mode":"single","channel_ids":[22],"allow_members":false},{"guild_id":3,"mode":"allowlist","channel_ids":[33,34],"allowed_role_id":9},{"guild_id":4,"mode":"denylist","channel_ids":[44,45]}]')
        self.assertEqual(routes[0], GuildRoute(1, 0, True, 0))
        self.assertEqual(routes[1], GuildRoute(2, 22, False, 0))
        self.assertEqual(parse_guilds(serialize_guilds(routes, policies)), (routes, policies))
        for gid, cid, parent, expected in ((1, 100, None, True), (2, 22, None, True), (2, 23, None, False), (2, 90, 22, True), (3, 34, None, True), (3, 33, 22, False), (4, 44, None, False), (4, 91, 45, False), (4, 44, 46, False), (4, 91, 46, True), (8, 100, None, False)):
            with self.subTest(gid=gid,cid=cid,parent=parent):
                route = next((r for r in routes if r.guild_id == gid), None)
                self.assertEqual(channel_allowed(route, policy_for(policies, gid), cid, parent), expected)
        self.assertFalse(member_allowed(routes[1], 5, 6, set()))
        self.assertTrue(member_allowed(routes[1], 5, 5, set()))
        self.assertFalse(member_allowed(routes[2], 5, 6, set()))
        self.assertTrue(member_allowed(routes[2], 5, 6, {9}))
        self.assertEqual(hint_target(routes[1], None, 23), 22)
        self.assertIsNone(hint_target(routes[3], policy_for(policies,4),44))

    def test_invalid_registry_fails_closed(self):
        invalid = ('{}', '[null]', '[{"guild_id":true,"mode":"all"}]', '[{"guild_id":1,"mode":"all","channel_ids":[2]}]', '[{"guild_id":1,"mode":"single"}]', '[{"guild_id":1,"mode":"single","channel_ids":[2,3]}]', '[{"guild_id":1,"mode":"single","channel_ids":[2],"channel_id":3}]', '[{"guild_id":1,"mode":"allowlist","channel_ids":[]}]', '[{"guild_id":1,"mode":"denylist","channel_ids":[2,2]}]', '[{"guild_id":1,"mode":"denylist","channel_ids":[true]}]', '[{"guild_id":1,"mode":"all","allow_members":"false"}]', '[{"guild_id":1,"mode":"all","allowed_role_id":-1}]', '[{"guild_id":1,"mode":"all","unknown":true}]', '[{"guild_id":1,"guild_id":2,"mode":"all"}]', '[{"guild_id":1,"mode":"all"},{"guild_id":1,"mode":"all"}]', json.dumps([{'guild_id':i+1,'mode':'all'} for i in range(35)]))
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_guilds(raw)
        self.assertEqual(parse_guilds('[]'), ((), ()))

    def test_migrate_both_profiles_preserves_effective_access(self):
        base = {'DISCORD_GUILD_ID':'11','DISCORD_CHANNEL_ID':'22','ALLOWED_ROLE_ID':'9',
                'ADDITIONAL_GUILDS_JSON':'[{"guild_id":44,"channel_id":55,"allow_members":false}]',
                'GUILD_CHANNEL_POLICIES_JSON':'[{"guild_id":44,"mode":"denylist","channel_ids":[99]},{"guild_id":11,"mode":"all"}]'}
        for profile, extra in [('mena', {'ALLOW_MEMBERS':'false'}),('lab-class', {'CLASS_GUILD_ID':'66','CLASS_CHANNEL_ID':'77','CLASS_ENABLED':'false','LAB_ALLOW_MEMBERS':'true','LAB_ALLOWED_ROLE_ID':'7'})]:
            with self.subTest(profile=profile):
                e = base | extra
                old_routes, old_policies = effective_routes(e,profile)
                text='\r\n'.join(['# note','DISCORD_TOKEN="fake # value"','CUSTOM=hello']+[f"{k}='{v}'" for k,v in e.items()])+'\r\n'
                new,count = migrate_text(text,profile)
                self.assertEqual(count,len(old_routes))
                self.assertIn('DISCORD_TOKEN="fake # value"\r\n',new)
                self.assertIn('CUSTOM=hello\r\n',new)
                self.assertIn('# note\r\n',new)
                self.assertNotIn('\n',new.replace('\r\n',''))
                registry = next(l.split('=',1)[1][1:-1] for l in new.splitlines() if l.startswith('GUILDS_JSON='))
                new_routes,new_policies = parse_guilds(registry)
                self.assertEqual(new_routes,old_routes)
                self.assertEqual(set(new_policies),set(old_policies))
                self.assertEqual(migrate_text(new,profile),(new,count))
                for key in ROUTE_KEYS-{'GUILDS_JSON'}:
                    self.assertFalse(any(l.startswith(key+'=') for l in new.splitlines()))
                for route in old_routes:
                    for cid in (22,55,77,99,100):
                        for parent in (None,22,55,77,99):
                            before=channel_allowed(route,policy_for(old_policies,route.guild_id),cid,parent)
                            after=channel_allowed(route,policy_for(new_policies,route.guild_id),cid,parent)
                            self.assertEqual(before,after)
                if profile=='lab-class':
                    self.assertEqual(new_routes[1],GuildRoute(66,77,False,9))

    def test_canonical_authority_and_legacy_fallback(self):
        e={'GUILDS_JSON':'[{"guild_id":3,"mode":"all"}]','DISCORD_GUILD_ID':'not-an-id','DISCORD_CHANNEL_ID':'bad'}
        for profile in ('mena','lab-class'):
            self.assertEqual(effective_routes(e,profile),parse_guilds(e['GUILDS_JSON']))
            with self.assertRaises(ValueError): effective_routes({'GUILDS_JSON':'[]'},profile)
        r,p=effective_routes({'DISCORD_GUILD_ID':'1','DISCORD_CHANNEL_ID':'2'},'lab-class')
        self.assertEqual((r,p),((GuildRoute(1,2),),()))

    def test_preview_backup_and_ambiguous_refusal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{},clear=True):
            env=Path(tmp)/'.env'; raw=b'DISCORD_GUILD_ID=1\r\nDISCORD_CHANNEL_ID=2\r\nOWNER_USER_ID=3\r\nTOKEN=secret\r\n'
            env.write_bytes(raw)
            self.assertEqual(migrate_file(env,'mena'),(True,1,None))
            self.assertEqual(env.read_bytes(),raw)
            changed,count,backup=migrate_file(env,'mena',apply=True)
            self.assertTrue(changed);self.assertEqual(count,1);self.assertEqual(backup.read_bytes(),raw)
            self.assertTrue(backup.name.startswith('.env.guild-backup-'))
            self.assertEqual(migrate_file(env,'mena',apply=True),(False,1,None))
            if os.name!='nt': self.assertEqual(backup.stat().st_mode&0o777,0o600)
            for suffix in (b'DISCORD_GUILD_ID=3\r\n',b'OTHER=${DISCORD_GUILD_ID}\r\n',b'BAD="line\r\nnext"\r\n',b'WRONG\r\n'):
                env.write_bytes(raw+suffix)
                with self.assertRaises(ValueError): migrate_file(env,'mena',apply=True)
                self.assertEqual(env.read_bytes(),raw+suffix)
            env.write_bytes(raw)
            with patch.dict(os.environ,{'DISCORD_GUILD_ID':'9'}):
                with self.assertRaises(ValueError): migrate_file(env,'mena',apply=True)
            self.assertEqual(env.read_bytes(),raw)
