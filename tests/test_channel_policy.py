import asyncio
import unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from botmenagerie.channel_policy import (GuildRoute, parse_additional_guilds, parse_policies, policy_for,
    member_allowed, channel_allowed, hint_target, native_channel_allowed)
from botmenagerie.shutdown import close_once, run_client


class ChannelPolicyTests(unittest.TestCase):
    def test_legacy_and_independent_modes(self):
        routes=(GuildRoute(1,11,True),GuildRoute(2,22,True,6),GuildRoute(3,33,False))
        policies=parse_policies('[{"guild_id":1,"mode":"all"},{"guild_id":2,"mode":"allowlist","channel_ids":[22,23]},{"guild_id":3,"mode":"denylist","channel_ids":[33,91]}]', (1,2,3))
        def allowed(gid,cid,parent=None):
            route=next((r for r in routes if r.guild_id==gid),None)
            return channel_allowed(route,policy_for(policies,gid),cid,parent)
        self.assertTrue(allowed(1,999)); self.assertTrue(allowed(1,99,999))
        self.assertTrue(allowed(2,23)); self.assertTrue(allowed(2,90,23))
        self.assertFalse(allowed(2,11)); self.assertFalse(allowed(2,23,90))
        self.assertFalse(allowed(3,33)); self.assertFalse(allowed(3,92,33)); self.assertFalse(allowed(3,91,34))
        self.assertTrue(allowed(3,92,34)); self.assertFalse(allowed(4,11))
        self.assertFalse(allowed(1,None)); self.assertFalse(allowed(1,99,99))
        self.assertTrue(channel_allowed(routes[0],None,11)); self.assertTrue(channel_allowed(routes[0],None,99,11))
        self.assertFalse(channel_allowed(routes[0],None,99)); self.assertFalse(channel_allowed(routes[0],None,11,99))
        self.assertTrue(member_allowed(routes[1],5,7,{6})); self.assertFalse(member_allowed(routes[1],5,7,set()))
        self.assertFalse(member_allowed(routes[2],5,7,{6})); self.assertTrue(member_allowed(routes[2],5,5,set()))
        self.assertIsNone(hint_target(routes[2],policies[2],33)); self.assertIsNone(hint_target(routes[0],policies[0],99))
        self.assertEqual(hint_target(routes[1],policies[1],99),22)
        self.assertIsNone(hint_target(routes[1],policies[1],99,23))
        self.assertEqual(hint_target(routes[0],None,99),11)
        self.assertFalse(channel_allowed(routes[0],policies[1],23))

    def test_policy_invalid_and_additional_routes(self):
        r=parse_additional_guilds('[{"guild_id":3,"channel_id":33,"allow_members":false,"allowed_role_id":6}]',(1,2))
        self.assertEqual(r,(GuildRoute(3,33,False,6),))
        for raw in ('[{"guild_id":1,"channel_id":33}]','[{"guild_id":3,"channel_id":true}]','[{"guild_id":3,"channel_id":33,"allow_members":"true"}]','[{"guild_id":3,"guild_id":4,"channel_id":33}]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError): parse_additional_guilds(raw,(1,2))
        for raw in ('{}','[{"guild_id":9,"mode":"all"}]','[{"guild_id":1,"mode":"any"}]','[{"guild_id":1,"mode":"allowlist"}]','[{"guild_id":1,"mode":"all","channel_ids":[2]}]','[{"guild_id":1,"mode":"denylist","channel_ids":[2,2]}]','[{"guild_id":1,"mode":"denylist","channel_ids":[true]}]','[{"guild_id":1,"mode":"all","mode":"denylist"}]','[{"guild_id":1,"mode":"all"},{"guild_id":1,"mode":"all"}]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError): parse_policies(raw,(1,2))
        self.assertEqual(parse_policies('[]',(1,)),())

    def test_native_permission_fail_closed(self):
        actor=NS(id=7); me=NS(id=9)
        c=NS(id=10,guild=NS(id=11,me=me),permissions_for=lambda u:NS(view_channel=True,send_messages=True))
        self.assertTrue(native_channel_allowed(c,11,10,actor))
        self.assertFalse(native_channel_allowed(c,12,10,actor))
        self.assertFalse(native_channel_allowed(c,11,12,actor))
        c.permissions_for=lambda u:NS(view_channel=True,send_messages=u.id!=9)
        self.assertFalse(native_channel_allowed(c,11,10,actor))
        self.assertFalse(native_channel_allowed(None,11,10,actor))

    def test_platform_local_runner(self):
        seen=[]
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): seen.append('closed')
            async def start(self,token):
                self.loop=asyncio.get_running_loop(); seen.append(token)
            def run(self,token,**kwargs): seen.append('default')
        client=Client()
        with patch('botmenagerie.shutdown.sys.platform','win32'):
            run_client(client,'fake')
        self.assertIsInstance(client.loop,asyncio.SelectorEventLoop)
        self.assertTrue(client.loop.is_closed()); self.assertEqual(seen,['fake','closed'])
        with patch('botmenagerie.shutdown.sys.platform','linux'):
            run_client(client,'fake')
        self.assertEqual(seen[-1],'default')


class ShutdownTests(unittest.IsolatedAsyncioTestCase):
    async def test_repeated_close_is_idempotent(self):
        c=NS(); r,d=AsyncMock(),AsyncMock()
        await asyncio.gather(close_once(c,r,d),close_once(c,r,d))
        await close_once(c,r,d)
        r.assert_awaited_once();d.assert_awaited_once()

    async def test_both_cleanup_paths_even_on_failure(self):
        for failing in ('runtime','discord'):
            c=NS(); r,d=AsyncMock(),AsyncMock()
            (r if failing=='runtime' else d).side_effect=RuntimeError(failing)
            with self.assertRaisesRegex(RuntimeError,failing): await close_once(c,r,d)
            r.assert_awaited_once();d.assert_awaited_once()
