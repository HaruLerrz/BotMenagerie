import os
from pathlib import Path

import pytest

from botmenagerie.setup_model import EnvDocument, SetupError, field_specs, read_env, save_env


TEMPLATE = b'# ---\n# \xe2\x94\x80\xe2\x94\x80 01 | Identity \xe2\x94\x80\xe2\x94\x80\n# Label\nBOT_NAME=Menagerie\nAPI_KEY=\nFLAG=true\nLIMIT=5\nGUILDS_JSON=[]\n'


def test_field_metadata():
    fields = {f.key: f for f in field_specs(TEMPLATE)}
    assert len(fields) == 5
    assert fields['API_KEY'].secret
    assert fields['BOT_NAME'].help == 'Label'
    assert fields['GUILDS_JSON'].kind == 'guilds'
    assert fields['FLAG'].kind == 'boolean'
    assert fields['LIMIT'].kind == 'integer'


def test_preserve_untouched_literal_and_encoding():
    original = b'\xef\xbb\xbf# local note\r\nUNKNOWN="private # value"\r\nBOT_NAME = Old # note\r\nOTHER=exact\r\n'
    doc = EnvDocument(original)
    staged = doc.stage({'BOT_NAME': "new 'name' \\ test"}, allowed={'BOT_NAME'})
    assert staged.startswith(b'\xef\xbb\xbf# local note\r\nUNKNOWN="private # value"\r\n')
    assert staged.endswith(b'OTHER=exact\r\n')
    assert EnvDocument(staged).values()['BOT_NAME'] == "new 'name' \\ test"
    assert doc.changed_keys(staged) == ('BOT_NAME',)
    assert doc.stage({'BOT_NAME': 'Old'}, allowed={'BOT_NAME'}) == original


@pytest.mark.parametrize('payload', [b'A=1\nA=2\n', b'A=$HOME\n', b'A="a\nb"\n', b'A=1\r\nB=2\n', b'A=\x00', b'\xff'])
def test_refuse_unsupported_input(payload):
    with pytest.raises(SetupError):
        EnvDocument(payload)


def test_explicit_save_and_backup(tmp_path):
    path = tmp_path / '.env'
    before, after = b'BOT_NAME=Old\n', b'BOT_NAME=New\n'
    assert read_env(path) is None
    assert save_env(path, before, original=None) is None
    assert not path.exists()
    save_env(path, before, original=None, apply=True)
    assert read_env(path).original == before
    assert save_env(path, after, original=before) is None
    assert path.read_bytes() == before
    backup = save_env(path, after, original=before, apply=True)
    assert backup.read_bytes() == before
    assert path.read_bytes() == after
    if os.name == 'posix':
        assert path.stat().st_mode & 0o777 == 0o600
        assert backup.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SetupError):
        save_env(path, before, original=before, apply=True)
    assert path.read_bytes() == after


def test_no_secret_values_in_errors_or_preview():
    doc = EnvDocument(b'API_KEY=secret-value\n')
    with pytest.raises(SetupError) as error:
        doc.stage({'API_KEY': '$secret-value'}, allowed={'API_KEY'})
    assert 'secret-value' not in str(error.value)
    assert doc.changed_keys(b'API_KEY=other-secret\n') == ('API_KEY',)


def test_refuse_symlink(tmp_path):
    target = tmp_path / 'target'
    target.write_bytes(b'BOT_NAME=Old\n')
    path = tmp_path / '.env'
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip('Symlinks unavailable')
    with pytest.raises(SetupError):
        read_env(path)
    with pytest.raises(SetupError):
        save_env(path, b'BOT_NAME=New\n', original=target.read_bytes(), apply=True)
    assert target.read_bytes() == b'BOT_NAME=Old\n'


def test_packaged_canonical_template():
    fields = field_specs()
    assert len(fields) == len({f.key for f in fields}) == 80
    assert len({f.section for f in fields}) == 7
    assert {f.key for f in fields if f.secret} == {'API_KEY', 'DISCORD_TOKEN'}
    original = Path(__file__).resolve().parents[1] / '.env.example'
    if original.is_file():
        from botmenagerie.setup_model import template_bytes
        assert original.read_bytes() == template_bytes()
