"""The rendered identity and editor language should not depend on the entry point."""
import io
import sys

import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.config import Config
from botmenagerie.setup_model import SetupError

ROLE = '  {{BOT_NAME}}\r\n{"name":"{name}"}\r\n' + chr(96)*3 + 'py\r\nprint({42})\r\n' + chr(96)*3 + '\r\n'


def session_at(root, extra=''):
    (root / 'persona.txt').write_bytes(ROLE.encode())
    env = ('DISCORD_TOKEN=fixture\nOWNER_USER_ID=8\nPROVIDER=ollama\nMODEL=offline\n'
           'GUILDS_JSON=[{"guild_id":1,"channel_ids":[2]}]\nCOMMAND_GROUP=separate\n' + extra)
    (root / '.env').write_bytes(env.encode())
    return wizard.Session(root, wizard.mena_profile())


@pytest.mark.parametrize(('raw', 'expected'), [
    ('', 'Menagerie'), ("BOT_NAME='   雲  '\n", '雲'),
    ("BOT_NAME='Nova {name}'\nPROMPT_FILE=' persona.txt '\n", 'Nova {name}'),
])
def test_role_preview_is_the_runtime_string(tmp_path, raw, expected):
    s = session_at(tmp_path, raw)
    cfg = Config.from_env(s.document.values(), root=tmp_path)
    assert s.name() == expected == cfg.bot_name
    assert s.selected_prompt() == 'persona.txt'
    preview = s.preview_prompt(s.read_prompt())
    assert preview == cfg.system_prompt
    assert preview.startswith(expected + '\n{"name":"{name}"}') and 'print({42})' in preview
    assert '{{BOT_NAME}}' not in preview and 'separate' not in preview
    assert cfg.command_group == 'separate' and not s.preview()
    assert (tmp_path / 'persona.txt').read_bytes() == ROLE.encode()


@pytest.mark.parametrize('key,raw', [
    ('BOT_NAME', ''), ('BOT_NAME', '  '), ('BOT_NAME', 'a' * 65), ('PROMPT_FILE', ' '),
])
def test_invalid_identity_is_not_previewed(tmp_path, key, raw):
    s = session_at(tmp_path, key + "='" + raw + "'\n")
    with pytest.raises(ValueError, match=key):
        Config.from_env(s.document.values(), root=tmp_path)
    with pytest.raises(SetupError, match=key):
        s.preview_prompt(s.read_prompt())


@pytest.mark.parametrize('plain', ['', '   ', 'x' * 65537, 'A\x00B'])
def test_refuse_invalid_text_without_rewriting_source(tmp_path, plain):
    s = session_at(tmp_path)
    with pytest.raises(SetupError):
        s.preview_prompt(plain)
    assert (tmp_path / 'persona.txt').read_bytes() == ROLE.encode()


def test_fixed_profile_language_and_literal_braces(tmp_path):
    template = '# ── 01 | Test ──\nUI_LOCALE=en\nCOMMAND_GROUP=example\n'
    profile = wizard.Profile(template.encode(), lambda v, r: None, frozenset(), fixed_name='Fixed')
    s = wizard.Session(tmp_path, profile)
    assert s.preview_prompt('{{BOT_NAME}} {other}').startswith('Fixed {other}')
    assert '# Role\nGuide' in s.draft(role='Guide')
    s.set('UI_LOCALE', 'zh-TW')
    assert '# 角色\nGuide' in s.draft(role='Guide')


@pytest.mark.parametrize('locale,head', [('en', '# Role'), ('EN', '# Role'), ('zh-TW', '# 角色')])
def test_guided_draft_language_cli_terminal_and_no_save(tmp_path, monkeypatch, capsys, locale, head):
    s = session_at(tmp_path, f'UI_LOCALE={locale}\nOUTPUT_LOCALE=zh-TW\n')
    monkeypatch.setattr(sys, 'stdin', io.StringIO('{"role":"Guide"}'))
    assert wizard.main(['prompt-generate', '--root', str(tmp_path)]) == 0
    draft = capsys.readouterr().out
    assert head + '\nGuide' in draft and draft.strip() == s.draft(role='Guide').strip()
    answers = iter(['p', 'g', 'Guide', '', '', '', '', '.cancel', 'q'])
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: True)
    monkeypatch.setattr('builtins.input', lambda *args: next(answers))
    wizard.terminal(s)
    assert draft.strip() in capsys.readouterr().out
    assert not s.preview() and s.path.read_bytes() == s.original
    assert (tmp_path / 'persona.txt').read_bytes() == ROLE.encode()


def test_new_target_needs_save_then_reload_and_current_configuration(tmp_path):
    s = session_at(tmp_path)
    old = s.read_prompt()
    backup = s.save_prompt('Changed', apply=True)
    other = tmp_path / 'second.txt'
    other.write_bytes(b'Second\r\n')
    s.set('PROMPT_FILE', other.name)
    with pytest.raises(SetupError):
        s.save_prompt('Write to draft selection', apply=True)
    s.save(apply=True)
    with pytest.raises(SetupError):
        s.save_prompt('Write without reloading', apply=True)
    assert s.read_prompt() == 'Second\r\n'
    with pytest.raises(SetupError):
        s.restore_prompt(backup.name, apply=True)
    assert other.read_bytes() == b'Second\r\n'
    s.path.write_bytes(s.original + b"BOT_NAME='external'\n")
    with pytest.raises(SetupError):
        s.save_prompt('Write after external edit', apply=True)
    assert other.read_bytes() == b'Second\r\n'
    assert (tmp_path / 'persona.txt').read_bytes() == b'Changed'
    assert (tmp_path / backup).read_bytes() == old.encode()


def test_changing_target_even_after_reading_a_draft_requires_reload(tmp_path):
    s = session_at(tmp_path)
    s.read_prompt()
    (tmp_path / 'other.txt').write_bytes(b'B')
    s.set('PROMPT_FILE', 'other.txt')
    assert s.read_prompt() == 'B'
    s.save(apply=True)
    with pytest.raises(SetupError):
        s.save_prompt('Wrong content', apply=True)
    assert (tmp_path / 'other.txt').read_bytes() == b'B'
    assert s.read_prompt() == 'B'
    backup = s.save_prompt('C', apply=True)
    assert (tmp_path / backup).read_bytes() == b'B'


def test_guided_cli_invalid_draft_input_safe_error(tmp_path, monkeypatch, capsys):
    s = session_at(tmp_path, 'UI_LOCALE=en\n')
    for raw in ('{"rules":"\\u0000"}', '{"role":"a","role":"b"}', '{"role":"' + '字' * 25000 + '"}'):
        monkeypatch.setattr(sys, 'stdin', io.StringIO(raw))
        assert wizard.main(['prompt-generate', '--root', str(tmp_path)]) == 2
        captured = capsys.readouterr()
        assert not captured.out and captured.err and '字' not in captured.err
    assert s.path.read_bytes() == s.original


def test_cli_and_tui_preview_are_explicit_local_actions(tmp_path, monkeypatch, capsys):
    s = session_at(tmp_path)
    rendered = Config.from_env(s.document.values(), root=tmp_path).system_prompt
    assert wizard.main(['prompt-preview', '--root', str(tmp_path)]) == 0
    assert capsys.readouterr().out.rstrip() == rendered
    monkeypatch.setattr(sys, 'stdin', io.StringIO())
    monkeypatch.setattr(sys.stdin, 'isatty', lambda: True)
    actions = iter(['p', 'v', 'q'])
    monkeypatch.setattr('builtins.input', lambda *args: next(actions))
    wizard.terminal(s)
    out = capsys.readouterr().out
    assert rendered in out and 'DISCORD_TOKEN: fixture' not in out
    assert not s.preview() and s.path.read_bytes() == s.original
    assert (tmp_path / 'persona.txt').read_bytes() == ROLE.encode()


def test_selection_requires_reload_before_preview(tmp_path):
    s = session_at(tmp_path)
    previous = s.read_prompt()
    (tmp_path / 'new.txt').write_text('New', encoding='utf-8')
    s.set('PROMPT_FILE', 'new.txt')
    with pytest.raises(SetupError):
        s.preview_prompt(previous)
    s.save(apply=True)
    with pytest.raises(SetupError):
        s.preview_prompt(previous)
    assert s.preview_prompt(s.read_prompt()).startswith('New')
