import pytest
from botmenagerie.setup_wizard import Profile, Session, main
from botmenagerie.setup_model import SetupError

TEMPLATE = '# ── 01 | Identity ──\nBOT_NAME=Example\nALT_TOKEN=replace_me\nPROMPT_FILE=persona.txt\nFLAG=true\n'.encode()


def profile():
    def validate(values, root):
        if values.get('FLAG') not in ('true', 'false'):
            raise ValueError('invalid flag')
    return Profile(TEMPLATE, validate, frozenset({'ALT_TOKEN'}), 'Example')


def test_external_profile_mask_and_preserve(tmp_path, capsys):
    p = profile()
    assert {x.key for x in p.fields() if x.secret} == {'ALT_TOKEN'}
    path = tmp_path / '.env'
    path.write_bytes(b'ALT_TOKEN=private\nUNKNOWN=secret\nFLAG=true\n')
    s = Session(tmp_path, p)
    assert s.name() == 'Example'
    s.set('FLAG', 'false')
    s.save(apply=True)
    assert b'ALT_TOKEN=private\nUNKNOWN=secret\n' in path.read_bytes()
    assert main(['list', '--root', str(tmp_path)], profile=p) == 0
    output = capsys.readouterr().out
    assert 'private' not in output and 'secret' not in output


def test_external_profile_invalid_no_save(tmp_path):
    s = Session(tmp_path, profile())
    s.set('FLAG', 'wrong')
    with pytest.raises(SetupError):
        s.save(apply=True)
    assert not (tmp_path / '.env').exists()


def test_template_init_explicit(tmp_path):
    args = ['init', '--root', str(tmp_path)]
    assert main(args, profile=profile()) == 0
    assert not (tmp_path / '.env').exists()
    assert main(args + ['--apply'], profile=profile()) == 0
    assert (tmp_path / '.env').read_bytes() == TEMPLATE
    assert main(args + ['--apply'], profile=profile()) == 2


def test_private_prompt_export_and_load(tmp_path):
    prompt = tmp_path / 'persona.txt'
    prompt.write_text('original', encoding='utf-8')
    s = Session(tmp_path, profile())
    assert s.read_prompt() == 'original'
    name = s.export_prompt('new {{BOT_NAME}} {"x": 1}')
    assert name.parts[0] == '.env.private'
    assert (tmp_path / name).read_text(encoding='utf-8') == 'new {{BOT_NAME}} {"x": 1}'
    assert prompt.read_text(encoding='utf-8') == 'original'
    assert name != s.export_prompt('second')

def test_explicit_prompt_stage_and_commit(tmp_path):
    (tmp_path / 'persona.txt').write_text('original', encoding='utf-8')
    s = Session(tmp_path, profile())
    name = s.stage_prompt('edited {{BOT_NAME}} and literal {JSON}')
    assert name.as_posix().startswith('.env.private/')
    assert s.value('PROMPT_FILE') == name.as_posix()
    assert not (tmp_path / '.env').exists()
    assert s.read_prompt() == 'edited {{BOT_NAME}} and literal {JSON}'
    assert 'PROMPT_FILE' in s.preview()
    s.save(apply=True)
    assert 'PROMPT_FILE=' in (tmp_path / '.env').read_text(encoding='utf-8')
    assert (tmp_path / 'persona.txt').read_text(encoding='utf-8') == 'original'
    assert Session(tmp_path, profile()).read_prompt() == 'edited {{BOT_NAME}} and literal {JSON}'


def test_cli_prompt_activation_requires_explicit_apply(tmp_path, monkeypatch, capsys):
    import io
    monkeypatch.setattr('sys.stdin', io.StringIO('local prompt'))
    assert main(['prompt-draft', '--root', str(tmp_path), '--activate'], profile=profile()) == 2
    assert not (tmp_path / '.env').exists()
    monkeypatch.setattr('sys.stdin', io.StringIO('local prompt'))
    assert main(['prompt-draft', '--root', str(tmp_path), '--apply', '--activate'], profile=profile()) == 0
    assert Session(tmp_path, profile()).read_prompt() == 'local prompt'
    assert 'local prompt' not in capsys.readouterr().out


@pytest.mark.parametrize('failure', [ImportError, RuntimeError, OSError])
def test_gui_failure_points_to_installable_tui(tmp_path, monkeypatch, capsys, failure):
    import sys
    from types import SimpleNamespace

    def unavailable():
        raise failure('private display details')

    fake = None if failure is ImportError else SimpleNamespace(Tk=unavailable, ttk=object())
    monkeypatch.setitem(sys.modules, 'tkinter', fake)
    assert main(['gui', '--root', str(tmp_path)], profile=profile()) == 2
    out, err = capsys.readouterr()
    assert not out and 'private display details' not in err
    assert 'setup-tui' not in err
    assert err.strip().endswith('python -m botmenagerie.setup_wizard tui')
    assert not list(tmp_path.iterdir())
