"""Offline first-run tests; use actual setup_model and bundled package resources."""
from pathlib import Path
from unittest.mock import patch

import pytest

from botmenagerie.bootstrap import init_profile
from botmenagerie.setup_model import SetupError


def test_init_preview_is_read_only(tmp_path):
    assert init_profile(tmp_path, apply=False) is True
    assert list(tmp_path.iterdir()) == []


def test_first_init_creates_both_files(tmp_path):
    assert init_profile(tmp_path, apply=True) is True
    assert (tmp_path / '.env').is_file()
    assert (tmp_path / 'persona.txt').is_file()
    assert 'PROMPT_FILE=persona.txt' in (tmp_path / '.env').read_text(encoding='utf-8')


def test_existing_persona_is_preserved(tmp_path):
    (tmp_path / 'persona.txt').write_text('MY OWN ROLE', encoding='utf-8')
    assert init_profile(tmp_path, apply=True) is False
    assert (tmp_path / 'persona.txt').read_text(encoding='utf-8') == 'MY OWN ROLE'


def test_existing_env_is_preserved(tmp_path):
    (tmp_path / '.env').write_text('SENSITIVE=unchanged', encoding='utf-8')
    with pytest.raises(SetupError):
        init_profile(tmp_path, apply=True)
    assert (tmp_path / '.env').read_text(encoding='utf-8') == 'SENSITIVE=unchanged'


def test_failure_rolls_back_new_persona(tmp_path):
    with patch('botmenagerie.bootstrap.save_env', side_effect=SetupError('simulated')) as save:
        with pytest.raises(SetupError):
            init_profile(tmp_path, apply=True)
        save.assert_called_once()
    assert not (tmp_path / 'persona.txt').exists()
    assert not (tmp_path / '.env').exists()


def test_symlink_is_rejected(tmp_path):
    try:
        (tmp_path / 'persona.txt').symlink_to(tmp_path / 'missing.txt')
    except (OSError, NotImplementedError):
        pytest.skip('OS cannot create symbolic links')
    with pytest.raises(SetupError):
        init_profile(tmp_path, apply=True)
    assert not (tmp_path / '.env').exists()
