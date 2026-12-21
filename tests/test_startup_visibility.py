"""Verify the real file → CLI → discord.py path, with no login or paid generation."""
import codecs
import os
import sys
from unittest.mock import patch

import pytest

from botmenagerie import cli, discord_bot
from botmenagerie.setup_model import FieldError
from botmenagerie.setup_wizard import Session, mena_profile
from test_parity import FakeProvider
from test_slash_visibility import group, interaction, submit


def profile(root, value, bom, comment, newline):
    (root / 'persona.txt').write_bytes(b'Synthetic role.')
    lines = ['# Offline profile'] if comment else []
    if value is not None:
        lines.append('PUBLIC_DEFAULT=' + value)
    lines += ['OWNER_USER_ID=303', 'DISCORD_TOKEN=fixture-only-token', 'API_KEY=fixture-only-key',
              'MODEL=offline', 'GUILDS_JSON=[{"guild_id":101,"channel_ids":[202],"allow_members":false}]',
              'COOLDOWN_SECONDS=0', 'CUSTOM_NOTE=保留', 'COMMAND_GROUP=garden']
    payload = (codecs.BOM_UTF8 if bom else b'') + (newline.join(lines) + newline).encode()
    (root / '.env').write_bytes(payload)
    return payload


async def exercise_cli(action, expected, overrides, capsys):
    provider = FakeProvider()
    # Fresh process view for each launch. In particular, check cannot seed run.
    with (patch.dict(os.environ, overrides, clear=True),
          patch.object(sys, 'argv', ['botmenagerie', action]),
          patch.object(cli, 'TextNormalizer', wraps=cli.TextNormalizer) as normalizer,
          patch.object(discord_bot, 'create_provider', return_value=provider),
          patch.object(cli, 'run_client') as login,
          patch.object(cli, 'logging')):
        try:
            if expected is None:
                with pytest.raises(SystemExit) as raised:
                    cli.main()
                assert raised.value.code == 2
                out = capsys.readouterr()
                assert 'PUBLIC_DEFAULT' in out.err and 'fixture-only-' not in out.out + out.err
                login.assert_not_called()
                normalizer.assert_not_called()
                assert not provider.calls
                return
            cli.main()
            normalizer.assert_called_once()
            cfg = normalizer.call_args.args[0]
            assert cfg.public_default is expected
            assert cfg.discord_token == 'fixture-only-token' and cfg.api_key == 'fixture-only-key'
            if action == 'check':
                login.assert_not_called()
                out = capsys.readouterr()
                assert 'Configuration OK' in out.out and 'fixture-only-' not in out.out + out.err
                return

            login.assert_called_once()
            bot, token = login.call_args.args
            assert token == cfg.discord_token
            command = group(bot).get_command('ask')
            assert command.parameters[1].name == 'public'
            assert command.parameters[1].default is expected
            assert str(expected).lower() in command.parameters[1].description
            for choice in (None, False, True):
                event = interaction()
                options = [] if choice is None else [('public', choice)]
                await submit(bot, event, *options)
                private = not (expected if choice is None else choice)
                event.response.defer.assert_awaited_once_with(ephemeral=private, thinking=True)
                event.edit_original_response.assert_awaited_once()
            assert len(provider.calls) == 3
        finally:
            if login.called:
                await login.call_args.args[0].close()


@pytest.mark.parametrize('bom', [True, False])
@pytest.mark.parametrize('comment', [False, True])
@pytest.mark.parametrize('newline', ['\n', '\r\n'])
@pytest.mark.parametrize('value', ['false', 'true', None, '', 'not-valid'])
async def test_file_and_defer_before_and_after_unrelated_save(
        tmp_path, monkeypatch, capsys, value, bom, comment, newline):
    monkeypatch.chdir(tmp_path)
    payload = profile(tmp_path, value, bom, comment, newline)
    expected = {'false': False, 'true': True, None: True}.get(value)
    for saved in (False, True):
        s = Session(tmp_path, mena_profile())
        assert s.value('PUBLIC_DEFAULT') == ('true' if value is None else value)
        assert s.value('COMMAND_GROUP') == ('forest' if saved else 'garden')
        if expected is None:
            with pytest.raises(FieldError, match='PUBLIC_DEFAULT'):
                s.validate()
            s.set('COMMAND_GROUP', 'forest')
            with pytest.raises(FieldError, match='PUBLIC_DEFAULT'):
                s.save(apply=True)
            assert not s.configuration_backups()
        else:
            s.validate()
        for action in ('check', 'run'):
            await exercise_cli(action, expected, {}, capsys)
        assert s.path.read_bytes() == payload
        if saved or expected is None:
            break
        s.set('COMMAND_GROUP', 'forest')
        backup = s.save(apply=True)
        assert backup.read_bytes() == payload
        payload = payload.replace(b'COMMAND_GROUP=garden', b"COMMAND_GROUP='forest'")
        assert s.path.read_bytes() == payload


@pytest.mark.parametrize('value,override,expected', [
    ('false', 'true', True), ('true', 'false', False), (None, 'false', False),
    ('false', 'invalid', None), ('true', '', None),
])
async def test_process_precedence_is_separate_from_file_validation(
        tmp_path, monkeypatch, capsys, value, override, expected):
    monkeypatch.chdir(tmp_path)
    original = profile(tmp_path, value, True, False, '\r\n')
    with patch.dict(os.environ, {'PUBLIC_DEFAULT': override}, clear=True):
        s = Session(tmp_path, mena_profile())
        s.validate()
        assert s.value('PUBLIC_DEFAULT') == (value or 'true')
    for action in ('check', 'run'):
        await exercise_cli(action, expected, {'PUBLIC_DEFAULT': override}, capsys)
    assert s.path.read_bytes() == original
