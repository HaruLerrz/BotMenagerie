import ast
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS
from botmenagerie.config import Config
from botmenagerie.channel_policy import parse_policies, policy_for, native_channel_allowed
from botmenagerie.routing import authorized, hint_destination, ChannelScope, resolve_channel_scope


def test_config_and_route_isolation(tmp_path):
    (tmp_path/'persona.txt').write_text('example', encoding='utf-8')
    env=dict(PROVIDER='openai',MODEL='example',API_KEY='fake',DISCORD_TOKEN='fake',DISCORD_GUILD_ID='101',DISCORD_CHANNEL_ID='202',OWNER_USER_ID='303',PROMPT_FILE='persona.txt',ALLOW_MEMBERS='true',ADDITIONAL_GUILDS_JSON='[{"guild_id":404,"channel_id":505,"allowed_role_id":606}]')
    old=Config.from_env(env,root=tmp_path)
    assert authorized(old,101,202,707,set())
    assert not authorized(old,101,999,303,set())
    assert hint_destination(old,101,999,707,set())==202
    cfg=Config.from_env(env|{'GUILD_CHANNEL_POLICIES_JSON':'[{"guild_id":101,"mode":"all"},{"guild_id":404,"mode":"denylist","channel_ids":[505,909]}]'},root=tmp_path)
    assert authorized(cfg,101,999,707,set())
    assert not authorized(cfg,404,505,303,{606})
    assert not authorized(cfg,404,909,303,{606},scope=ChannelScope(404,909,303,506))
    assert not authorized(cfg,404,901,707,{606},scope=ChannelScope(404,901,707,505))
    assert authorized(cfg,404,901,707,{606},scope=ChannelScope(404,901,707,506))
    assert not authorized(cfg,404,506,707,set())
    assert not authorized(cfg,777,202,303,set())
    assert hint_destination(cfg,404,505,707,{606}) is None
    assert not authorized(cfg,404,901,707,{606},scope=ChannelScope(404,902,707,506))
    assert not authorized(replace(cfg,threads_enabled=False),404,901,707,{606},scope=ChannelScope(404,901,707,506))


def test_expanded_transport_recheck(config):
    cfg=replace(config,guild_channel_policies=parse_policies('[{"guild_id":101,"mode":"all"}]',(101,)))
    # Execute the actual nested transport functions, without Discord login or API calls.
    path=Path(__file__).parents[1]/'src/botmenagerie/discord_bot.py'
    tree=ast.parse(path.read_text(encoding='utf-8'))
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='build_client')
    funcs=[n for n in build.body if isinstance(n,ast.FunctionDef) and n.name in ('channel_scope','still_allowed')]
    ns=dict(cfg=cfg,discord=NS(),resolve_channel_scope=resolve_channel_scope,policy_for=policy_for,native_channel_allowed=native_channel_allowed,_role_ids=lambda a:set(),runtime=NS(authorized=lambda gid,cid,uid,roles,scope:authorized(cfg,gid,cid,uid,roles,scope=scope)))
    exec(compile(ast.Module(body=funcs,type_ignores=[]),str(path),'exec'),ns)
    actor=NS(id=303); channel=NS(id=900,guild=NS(id=101,me=NS(id=909)),permissions_for=lambda a:NS(view_channel=True,send_messages=True))
    scope=ns['channel_scope'](channel,101,900,actor)
    assert scope==ChannelScope(101,900,303)
    assert ns['still_allowed'](channel,101,900,actor,scope)
    channel.permissions_for=lambda a:NS(view_channel=True,send_messages=False)
    assert not ns['still_allowed'](channel,101,900,actor,scope)


def test_canonical_config_without_legacy_keys(tmp_path):
    import json
    (tmp_path/'persona.txt').write_text('example',encoding='utf-8')
    env=dict(PROVIDER='openai',MODEL='example',API_KEY='fake',DISCORD_TOKEN='fake',OWNER_USER_ID='303',PROMPT_FILE='persona.txt')
    env['GUILDS_JSON']=json.dumps([dict(guild_id=101,mode='all'),dict(guild_id=404,mode='single',channel_ids=[505],allow_members=False),dict(guild_id=606,mode='allowlist',channel_ids=[707,708],allowed_role_id=909)])
    cfg=Config.from_env(env,root=tmp_path)
    assert [r.guild_id for r in cfg.guild_routes]==[101,404,606]
    assert authorized(cfg,101,999,707,set())
    assert not authorized(cfg,404,505,707,set())
    assert authorized(cfg,404,505,303,set())
    assert not authorized(cfg,404,506,303,set())
    assert authorized(cfg,606,708,707,{909})
    assert not authorized(cfg,606,708,707,set())
    assert not authorized(cfg,999,708,303,set())
    # Canonical list is authoritative and independent of stale legacy values.
    same=Config.from_env(env|{'DISCORD_GUILD_ID':'stale','ALLOW_MEMBERS':'stale'},root=tmp_path)
    assert same.guild_routes==cfg.guild_routes and same.guild_channel_policies==cfg.guild_channel_policies
