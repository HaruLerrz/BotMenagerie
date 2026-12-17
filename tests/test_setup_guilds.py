import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from botmenagerie.setup_guilds import GuildEditError, read_registry, update_registry
from botmenagerie.channel_policy import parse_guilds
from botmenagerie.setup_wizard import Profile, Session
from botmenagerie.setup_model import SetupError


class GuildSetupTests(unittest.TestCase):
    def test_runtime_accepts_optional_mode_and_policy_defaults(self):
        rows = read_registry('[{"guild_id":123,"channel_ids":[456]}]', parse_guilds)
        self.assertEqual(rows[0]['mode'], 'single')
        self.assertTrue(rows[0]['allow_members'])
        self.assertEqual(rows[0]['allowed_role_id'], 0)

    def test_preserve_existing_hint_anchor(self):
        raw = '[{"guild_id":123,"mode":"allowlist","channel_ids":[456],"channel_id":789}]'
        result = update_registry(raw, parse_guilds, action='upsert', guild_id=123,
                                 mode='allowlist', channel_ids=(456, 457))
        self.assertEqual(json.loads(result)[0]['channel_id'], 789)

    def test_single_change_keeps_other_guilds(self):
        raw = '[{"guild_id":123,"mode":"single","channel_ids":[456]},' + (
            '{"guild_id":124,"mode":"single","channel_ids":[555]}]')
        output = update_registry(raw, parse_guilds, action='upsert',
                                 guild_id=123, mode='single', channel_ids=(999,))
        rows = json.loads(output)
        self.assertEqual(rows[0]['channel_ids'], [999])
        self.assertEqual(rows[1]['channel_ids'], [555])

    def test_bad_id_and_duplicate_field_fail_safely(self):
        with self.assertRaises(GuildEditError):
            update_registry('[]', parse_guilds, action='upsert',
                            guild_id=True, channel_ids=(99,))
        with self.assertRaises(GuildEditError):
            read_registry('[{"guild_id":123,"guild_id":124,"channel_ids":[456]}]',
                          parse_guilds)

    def test_preview_stages_without_changing_env(self):
        template = ('# ── 01 | Servers ──\nGUILDS_JSON=[]\n').encode('utf-8')
        profile = Profile(template, lambda values, root: parse_guilds(values['GUILDS_JSON']),
                          frozenset(), guild_validator=parse_guilds)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            session = Session(root, profile)
            session.change_guild(action='upsert', guild_id=123,
                                 mode='single', channel_ids=(456,))
            self.assertIn('GUILDS_JSON', session.preview())
            self.assertFalse((root / '.env').exists())
            session.save(apply=True)
            self.assertEqual(Session(root, profile).guild_entries()[0]['guild_id'], 123)

    def test_final_route_removal_refuses_legacy_fallback(self):
        template = ('# ── 01 | Servers ──\nGUILDS_JSON=[]\n').encode('utf-8')
        profile = Profile(template, lambda values, root: parse_guilds(values['GUILDS_JSON']),
                          frozenset(), guild_validator=parse_guilds)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.env').write_text(
                'GUILDS_JSON=[{"guild_id":123,"mode":"single","channel_ids":[456]}]\n'
                'DISCORD_GUILD_ID=999\nDISCORD_CHANNEL_ID=888\n', encoding='utf-8')
            session = Session(root, profile)
            with self.assertRaises(SetupError):
                session.change_guild(action='remove', guild_id=123)
            self.assertIn('123', (root / '.env').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
