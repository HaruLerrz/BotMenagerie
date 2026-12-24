"""New fragment pairs, reusing the existing transport assertions."""
import pytest
from test_reply_fidelity import test_preview_delivery_and_next_request as check_delivery


@pytest.mark.asyncio
@pytest.mark.parametrize('left,right', [('🪿🪿✨✨\n', '✨✨🦝🦝🦝'), ('一路順風……??', '??!!!??'), ('「對不起對不', '起……💦💦💦」'), ('哈！哈！！', '！！\n\n \t:🧋🧋 '), ('👩🏾\u200d💻👩🏾\u200d💻', '👩🏾\u200d💻!!!'), ('€100,000…？', '？！!?!?!!!'), ('> A\n> B\n', '> B\n> B!!'), ('🐦\u200d🔥🐦\u200d🔥\n', '\n\n🐦\u200d🔥🐦\u200d🔥')])
async def test_unseen_fragments(config_factory, monkeypatch, left, right):
    await check_delivery(config_factory, monkeypatch, left, right)
