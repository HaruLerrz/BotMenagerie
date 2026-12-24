"""Settings describe a file or draft. Its defaults must never appear as edits."""
import io
import json
from pathlib import Path
import sys

import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.config import Config, PRESET_URLS
from botmenagerie.setup_i18n import error_message, field_help
from botmenagerie.setup_model import EnvDocument, SetupError, template_bytes

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = '[{"guild_id":101,"channel_ids":[202],"allow_members":false}]'
SEPARATE = 'DISCORD_GUILD_ID=101\r\nDISCORD_CHANNEL_ID=202\r\nALLOW_MEMBERS=false\r\n'
WIDE = '[{"guild_id":101,"mode":"all","allow_members":true}]'


def session_at(root, extra='', *, routes=True):
    (root / 'persona.txt').write_text('Synthetic test role', encoding='utf-8')
    payload = ('# local note\r\nCUSTOM_UNKNOWN=preserve\r\n'
               'OWNER_USER_ID=303\r\nMODEL=offline\r\nDISCORD_TOKEN=fake-token\r\nAPI_KEY=fake-key\r\n'
               + ('GUILDS_JSON=' + REGISTRY + '\r\n' if routes else '') + extra)
    (root / '.env').write_bytes(payload.encode('utf-8-sig'))
    return wizard.Session(root, wizard.mena_profile())


def test_all_fields_and_no_write_on_implicit_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv('PUBLIC_DEFAULT', 'false')
    s = session_at(tmp_path)
    assert len(s.fields) == 77 and template_bytes() == (ROOT / '.env.example').read_bytes()
    assert 'INSTALL_EXTRAS' in (ROOT / 'compose.yaml').read_text()
    assert 'ARG INSTALL_EXTRAS=none' in (ROOT / 'Dockerfile').read_text()
    env = s.document.values()
    cfg = Config.from_env(env, root=tmp_path)
    for key, field in s.fields.items():
        if key in env:
            continue
        assert s.value(key) == field.default, key
        assert not s.preview() and s.staged() == s.original
    assert s.value('PUBLIC_DEFAULT') == str(cfg.public_default).lower() == 'true'
    assert s.value('ABOUT_PUBLIC') == str(cfg.about_public).lower() == 'false'
    assert '使用預設' in s.describe('PUBLIC_DEFAULT', 'zh-TW')
    assert 'default' in s.describe('THREADS_ENABLED', 'en')
    assert PRESET_URLS['openai'] in s.describe('BASE_URL', 'en')
    assert 'MESSAGE_CONTENT_INTENT' in s.describe('REPLY_TO_BOT_ENABLED', 'en')
    before = s.original
    s.validate()
    s.save(apply=False)
    assert s.path.read_bytes() == before
    s.set('BOT_NAME', 'Test')
    assert 'unsaved' in s.describe('BOT_NAME', 'en')
    assert s.preview() == ('BOT_NAME',)
    s.save(apply=True)
    assert s.path.read_bytes() == before + b"BOT_NAME='Test'\r\n"
    assert 'file' in s.describe('BOT_NAME', 'en')
    assert s.staged() == s.path.read_bytes()
    assert s.backup_records('env')[0].name


def test_template_is_not_a_running_configuration(tmp_path):
    s = wizard.Session(tmp_path, wizard.mena_profile())
    for key in ('DISCORD_TOKEN', 'MODEL', 'OWNER_USER_ID', 'GUILDS_JSON', 'API_KEY'):
        description = s.describe(key, 'en')
        assert 'required' in description.lower() and 'replace_' not in description
    assert 'template' in s.describe('PUBLIC_DEFAULT', 'en').lower()
    assert not s.preview() and not s.path.exists()


@pytest.mark.parametrize('key,raw', [
    ('ABOUT_PUBLIC', ''), ('PUBLIC_DEFAULT', 'neither'), ('URL_READ_MAX_LINKS', '999'),
    ('ALLOW_INSECURE_HTTP', ''), ('TIMEZONE', 'bad/no-valid-zone'), ('DATA_DIR', ''),
    ('INSTALL_EXTRAS', 'unrecognised'), ('MAX_CONCURRENT', '0'), ('UI_LOCALE', 'unsupported'),
    ('BASE_URL', 'http://example.org/bad'), ('PROMPT_FILE', 'missing.txt'),
])
def test_safe_validation_retains_invalid_edits(tmp_path, key, raw):
    s = session_at(tmp_path)
    original = s.original
    s.set(key, raw)
    if not raw:
        assert 'empty' in s.describe(key, 'en')
    with pytest.raises(SetupError) as caught:
        s.save(apply=True)
    for locale in ('en', 'zh-TW'):
        message = error_message(caught.value, locale)
        assert key in message and 'fake-' not in message and 'no-valid-zone' not in message
    assert s.value(key) == raw and s.path.read_bytes() == original
    assert not s.configuration_backups()


def test_file_missing_vs_explicit_blank_and_dependencies(tmp_path):
    s = session_at(tmp_path, 'PUBLIC_DEFAULT=\r\nHISTORY_ENABLED=false\r\nEXTRA_ENABLED=false\r\n')
    assert s.value('PUBLIC_DEFAULT') == '' and '空白' in s.describe('PUBLIC_DEFAULT', 'zh-TW')
    assert 'HISTORY_ENABLED' in s.describe('HISTORY_TURNS', 'en')
    for key in ('SEARCH_ENABLED', 'ATTACHMENTS_ENABLED', 'YOUTUBE_ENABLED', 'URL_READ_ENABLED'):
        assert 'EXTRA_ENABLED' in s.describe(key, 'en')
    assert 'EXTRA_ENABLED' not in s.describe('JSON_ENABLED', 'en')
    assert 'URL_READ_ENABLED' in s.describe('URL_READ_MAX_LINKS', 'en')
    assert '模型' in field_help(s.fields['URL_READ_ENABLED'])
    assert 'select' in field_help(s.fields['URL_READ_ENABLED'], 'en')
    s.set('PUBLIC_DEFAULT', 'true')
    s.set('EXTRA_ENABLED', 'true')
    assert 'EXTRA_ENABLED' not in s.describe('SEARCH_ENABLED', 'en')
    assert s.value('URL_READ_ENABLED') == 'false'
    s.validate()


@pytest.mark.parametrize('entry', ['structured', 'set_direct', 'set', 'config-import', 'guild-import'])
@pytest.mark.parametrize('clear', [True, False])
def test_no_unconfirmed_route_replacement_or_fallback(tmp_path, monkeypatch, capsys, entry, clear):
    s = session_at(tmp_path, SEPARATE, routes=clear)
    before = s.original
    payload = '[ ]' if clear else WIDE
    if entry in ('structured', 'set_direct'):
        with pytest.raises(SetupError):
            if entry == 'structured':
                s.set_guilds(payload)
            else:
                s.set('GUILDS_JSON', payload)
        assert not s.preview()
    else:
        args = [entry, '--root', str(tmp_path)]
        if entry == 'set':
            args += ['--key', 'GUILDS_JSON', '--stdin-value']
        if entry == 'config-import':
            payload = json.dumps({'MODEL': 'changed', 'GUILDS_JSON': payload})
        for flags in ([], ['--apply']):
            monkeypatch.setattr(sys, 'stdin', io.StringIO(payload))
            assert wizard.main(args + flags) == 2
            error = capsys.readouterr().err
            assert '101' not in error and 'fake-' not in error
    assert s.path.read_bytes() == before and not s.configuration_backups()
    assert not Config.from_env(EnvDocument(before).values(), root=tmp_path).allow_members


def test_cli_list_does_not_echo_and_duplicate_import_is_refused(tmp_path, capsys, monkeypatch):
    s = session_at(tmp_path)
    args = ['--root', str(tmp_path)]
    assert wizard.main(['list'] + args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == len(s.fields) == 77 and all(line.split()[1:] in (['[set]'], ['[unset]']) for line in lines)
    assert 'PUBLIC_DEFAULT [unset]' in lines and all('fake-' not in line for line in lines)
    monkeypatch.setattr(sys, 'stdin', io.StringIO('{"ABOUT_PUBLIC":"false","ABOUT_PUBLIC":"true"}'))
    assert wizard.main(['config-import', '--apply'] + args) == 2
    assert s.path.read_bytes() == s.original


def test_defaults_and_states_follow_draft_provider_without_staging(tmp_path):
    s = session_at(tmp_path)
    s.set('PROVIDER', 'azure')
    assert 'required' in s.describe('BASE_URL', 'en').lower()
    s.set('PROVIDER', 'ollama')
    assert PRESET_URLS['ollama'] in s.describe('BASE_URL', 'en')
    assert s.preview() == ('PROVIDER',)


@pytest.mark.parametrize('invalid', ['[broken]', '[{"guild_id":1,"channel_ids":[0]}]'])
def test_invalid_registry_offers_recovery_and_keeps_access_restricted(tmp_path, invalid):
    s = session_at(tmp_path, 'GUILDS_JSON=' + invalid + '\r\n', routes=False)
    for action in (s.validate, s.guild_entries, lambda: s.save(apply=True)):
        with pytest.raises(SetupError) as error:
            action()
        for locale, restore in (('zh-TW', '回復 .env'), ('en', 'Restore .env')):
            message = error_message(error.value, locale)
            assert 'GUILDS_JSON' in message and restore in message and invalid not in message
    assert not s.preview() and not s.configuration_backups() and s.path.read_bytes() == s.original
    # The local manual repair path works even when there is no verified backup.
    s.path.write_bytes(s.original.replace(invalid.encode(), REGISTRY.encode()))
    reopened = wizard.Session(tmp_path, wizard.mena_profile())
    reopened.validate()
    assert not reopened.guild_entries()[0]['allow_members']
    assert not reopened.changes and b'CUSTOM_UNKNOWN=preserve' in reopened.original


def test_empty_valid_registry_can_still_use_editor(tmp_path):
    s = session_at(tmp_path, 'GUILDS_JSON=[]\r\n', routes=False)
    assert s.guild_entries() == []
    with pytest.raises(SetupError) as error:
        s.validate()
    assert 'Edit servers' in error_message(error.value, 'en')
    s.change_guild(action='upsert', guild_id=101, channel_ids=(202,), allow_members=False)
    s.validate()
    assert s.preview() == ('GUILDS_JSON',) and s.path.read_bytes() == s.original


def test_same_role_approval_survives_an_unrelated_configuration_restore(tmp_path):
    s = session_at(tmp_path)
    s.set('ABOUT_PUBLIC', 'true')
    configuration = s.save(apply=True)
    original = s.read_prompt()
    role = s.save_prompt('Updated role', apply=True)
    assert s.backup_preview('prompt', role.name)['restorable']
    s.restore_configuration(configuration.name, apply=True)
    undo = s.restore_prompt(role.name, apply=True)
    assert s.read_prompt() == original
    assert (tmp_path / undo).read_bytes() == b'Updated role'
    assert not s.preview()


def test_unrelated_restore_does_not_bypass_a_later_role_change(tmp_path):
    s = session_at(tmp_path)
    s.set('ABOUT_PUBLIC', 'true')
    configuration = s.save(apply=True)
    s.read_prompt()
    role = s.save_prompt('Updated role', apply=True)
    assert s.backup_preview('prompt', role.name)['restorable']
    s.restore_configuration(configuration.name, apply=True)
    target = tmp_path / 'persona.txt'
    target.write_bytes(b'External change')
    with pytest.raises(SetupError, match='changed since preview'):
        s.restore_prompt(role.name, apply=True)
    with pytest.raises(SetupError, match='changed since'):
        s.save_prompt('Unrelated draft', apply=True)
    assert target.read_bytes() == b'External change'
