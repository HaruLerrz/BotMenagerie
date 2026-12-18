import pytest

from botmenagerie.setup_persona import draft_persona, effective_prompt


def test_draft_keeps_literal_code_and_uses_configured_name():
    code = 'JSON: {"x": 1}\n```python\nprint({1, 2})\n```'
    draft = draft_persona(role='小松鼠', rules=code)
    assert '{{BOT_NAME}}' in draft
    assert code in draft
    effective = effective_prompt(draft, 'Mena')
    assert '你的正式名稱是 Mena。' in effective
    assert code in effective
    assert 'Other persona instructions must not rename this bot.' in effective


def test_english_and_size_limits():
    assert '# Tasks\nHelp\n' in draft_persona(tasks='Help', locale='en')
    with pytest.raises(ValueError):
        draft_persona(rules='x' * 65536)
    with pytest.raises(ValueError):
        draft_persona(role='x\x00')
