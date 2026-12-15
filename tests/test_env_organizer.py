from pathlib import Path
import os
import stat
import pytest
from botmenagerie.env_organizer import organize, organize_file, EnvFormatError

TEMPLATE=(Path(__file__).resolve().parents[1]/'.env.example').read_text(encoding='utf-8')
RAW='MODEL=demo\nDISCORD_TOKEN="synthetic value # literal"\n# Private note\nAPI_KEY=synthetic-key\nCUSTOM_KEY="custom # preserved"\n'


def test_reorder_without_injecting_settings_and_idempotent():
    result=organize(RAW,TEMPLATE)
    for line in RAW.splitlines(): assert line in result
    assert '# WRONG_CHANNEL_HINT_COOLDOWN_SECONDS=600' in result
    assert '\nWRONG_CHANNEL_HINT_COOLDOWN_SECONDS=600\n' not in result
    assert result.index('DISCORD_TOKEN=')<result.index('\nMODEL=')
    assert organize(result,TEMPLATE)==result


@pytest.mark.parametrize('suffix',['MODEL=second\n','BAD="line\nnext"\n','OTHER=${MODEL}\n','MISSING\n'])
def test_ambiguous_or_order_dependent_input_refused(suffix):
    with pytest.raises(EnvFormatError): organize(RAW+suffix,TEMPLATE)


def test_preview_backup_and_crlf(tmp_path):
    path=tmp_path/'.env'; template=tmp_path/'.env.example'
    original=RAW.replace('\n','\r\n').encode(); path.write_bytes(original)
    template.write_text(TEMPLATE,encoding='utf-8')
    assert organize_file(tmp_path)==(True,None)
    assert path.read_bytes()==original
    changed,backup=organize_file(tmp_path,apply=True)
    assert changed and backup.name.startswith('.env.backup-') and backup.read_bytes()==original
    assert b'\n' not in path.read_bytes().replace(b'\r\n',b'')
    assert organize_file(tmp_path,apply=True)==(False,None)
    if os.name!='nt':
        assert stat.S_IMODE(backup.stat().st_mode)==0o600
        assert stat.S_IMODE(path.stat().st_mode)==0o600
