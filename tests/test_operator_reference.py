"""Generate and verify the operator reference without a login or network."""
import argparse
import ast
import asyncio
from dataclasses import fields
from pathlib import Path
import tempfile

import discord

from botmenagerie import __version__
from botmenagerie.config import Config
from botmenagerie.discord_bot import build_client
from botmenagerie.providers import Capabilities
from botmenagerie.runtime import Quota, Runtime
from botmenagerie.setup_i18n import field_help, section
from botmenagerie.setup_model import behavior_defaults, template_bytes
from botmenagerie.setup_wizard import Session, mena_profile

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'docs/OPERATOR-REFERENCE.md'
RENAMED = {
    'OWNER_USER_ID': 'owner_id', 'PROMPT_FILE': 'system_prompt', 'GUILDS_JSON': 'guild_routes',
    'GOOGLE_CLOUD_PROJECT': 'google_project', 'GOOGLE_CLOUD_LOCATION': 'google_location',
    'TIMEZONE': 'timezone_name', 'OUTPUT_TERMS_JSON': 'output_terms',
    'COLLAPSE_EMOJI_JSON': 'collapse_emoji', 'REMOVE_EMOJI_JSON': 'remove_emoji',
}


def consumers():
    """Index direct Config reads without importing optional cloud SDKs."""
    index = {}
    for source in sorted((ROOT / 'src/botmenagerie').glob('*.py')):
        if source.name == 'config.py':
            continue
        for node in ast.walk(ast.parse(source.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                obj = node.value
                if ((isinstance(obj, ast.Name) and obj.id in ('cfg', 'config')) or
                        (isinstance(obj, ast.Attribute) and obj.attr in ('cfg', 'config'))):
                    index.setdefault(node.attr, set()).add(source.name)
    return index


def field_rows(session):
    used = consumers()
    defaults = behavior_defaults()
    assert len(session.fields) == 80
    assert template_bytes().decode().replace('\r\n', '\n') == (ROOT / '.env.example').read_text(encoding='utf-8')
    assert set(defaults) == set(session.fields) - {'API_KEY', 'DISCORD_TOKEN', 'OWNER_USER_ID', 'MODEL'}
    attributes = {attr.name for attr in fields(Config)} | {'guild_routes'}
    last = None
    for key, spec in session.fields.items():
        if spec.section != last:
            last = spec.section
            yield ''
            yield '### ' + section(last) + ' / ' + section(last, 'en')
            yield ''
            yield '| 欄位 / Key | 缺省 / Default | 用途 / Purpose | 直接讀取 / Direct reads |'
            yield '| --- | --- | --- | --- |'
        if spec.secret:
            default = '機密 / Secret'
        elif key not in defaults:
            default = '必填 / Required'
        else:
            default = '`' + defaults[key] + '`' if defaults[key] else '空 / Blank'
        if key == 'ALLOW_INSECURE_HTTP':
            source = (ROOT / 'src/botmenagerie/config.py').read_text(encoding='utf-8')
            assert 'insecure = _bool(read("ALLOW_INSECURE_HTTP")' in source and 'allow_insecure=insecure and local' in source
            reader = '`config.py` → `_url`'
        elif key == 'INSTALL_EXTRAS':
            assert 'ARG INSTALL_EXTRAS=' + defaults[key] in (ROOT / 'Dockerfile').read_text()
            assert 'INSTALL_EXTRAS:-' + defaults[key] + '}' in (ROOT / 'compose.yaml').read_text()
            reader = '`compose.yaml` → `Dockerfile`'
        else:
            attr = RENAMED.get(key, key.lower())
            assert attr in attributes and attr in used, (key, attr)
            reader = f'`{attr}`<br>' + ', '.join(sorted(used[attr]))
        hints = field_help(spec) + '<br>' + field_help(spec, 'en')
        yield f'| `{key}` | {default} | {hints} | {reader} |'


class Offline:
    capabilities = Capabilities()

    async def complete(self, *args, **kwargs):
        raise AssertionError('Unexpected generation')

    async def close(self):
        pass


async def commands(root, locale):
    cfg = Config.from_env(dict(DISCORD_TOKEN='example', MODEL='synthetic', API_KEY='example',
                               OWNER_USER_ID='1', UI_LOCALE=locale,
                               GUILDS_JSON='[{"guild_id":2,"channel_ids":[3],"allow_members":false}]'), root=root)
    client = build_client(cfg, Runtime(cfg, Offline(), quota=Quota(':memory:')))
    try:
        group, = client.tree.get_commands(guild=discord.Object(id=2))
        assert len(group.commands) == 6
        rows = []
        for command in group.commands:
            rows.append((f'`/{group.name} {command.name}`', '—', command.description))
            for param in command.parameters:
                value = ('必填 / Required' if param.required else '—' if param.default is None
                         else '`' + str(param.default).lower() + '`')
                options = ', '.join(str(c.value) for c in param.choices)
                label = f'↳ `{param.name}`' + (f' ({options})' if options else '')
                rows.append((label, value, param.description))
        return rows
    finally:
        await client.close()


async def render():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / 'persona.txt').write_text('Synthetic fixture', encoding='utf-8')
        session = Session(root, mena_profile())
        lines = [
            '# 操作對照 / Operator reference', '',
            f'本表適用於 v{__version__}。由套件範本、精靈說明、程式直接讀取位置和離線 discord.py 指令樹產生。'
            '指令群與公開預設使用出廠值，實際部署請看 `help`。未啟動 Bot，未讀取操作者的設定。', '',
            f'Generated for v{__version__}. Run `python tests/test_operator_reference.py --write` from the checkout '
            'after an editable install. Run without `--write` to check. '
            'The index shows direct Config reads. Adapter and model support can differ.', '',
            '`ask` 只接受 `public`。私人選 `public=False`，公開選 `public=True`。'
            '省略時依 `PUBLIC_DEFAULT`，出廠公開。換版或切回後，獲准連線時逐伺服器確認同步並重開表單。'
            '欄位不符就取消。私人只限制 Discord 顯示。', '',
            'Use `public=False` for private Discord visibility and `public=True` for channel replies. '
            'Omission uses `PUBLIC_DEFAULT` (factory public). Providers may still receive the request. '
            'After an authorized switch in either direction, [verify each server](WINDOWS-UPDATE.md#sync) '
            'and reopen the form. Cancel if the options differ.', '',
            '## 六個指令 / Six commands', '',
            '| 指令與選項 / Option | 預設 / Default | 說明 | Description |',
            '| --- | --- | --- | --- |',
        ]
        zh, en = await commands(root, 'zh-TW'), await commands(root, 'en')
        for left, right in zip(zh, en, strict=True):
            assert left[:2] == right[:2]
            lines.append('| ' + ' | '.join([*left, right[2]]) + ' |')
        lines.extend(['', '## 80 個設定 / 80 settings', '',
                      'GUI、TUI 和 CLI 共用設定欄位與驗證。機密、範例及占位內容不列為預設。'
                      '`GUILDS_JSON=[]` 需補授權路由。API 憑證及內建網址依服務商決定。', '',
                      'All editors share field definitions and validation. Blank defaults can be conditional. '
                      'Configure a route before starting. See [daily settings](CONFIGURATION.md#daily).'])
        lines.extend(field_rows(session))
        return '\n'.join(lines) + '\n'


def test_generated_operator_reference():
    assert REFERENCE.read_text(encoding='utf-8') == asyncio.run(render())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    if parser.parse_args().write:
        REFERENCE.write_bytes(asyncio.run(render()).encode('utf-8'))
    test_generated_operator_reference()
    print('80 fields and six commands verified')


def test_daily_table_factory_values_match_packaged_fields():
    defaults = behavior_defaults()
    daily = (ROOT / 'docs/CONFIGURATION.md').read_text(encoding='utf-8').split('<a id="daily"></a>')[1]
    rows = daily.split('## Identity, access')[0].splitlines()
    keys = set()
    for row in rows:
        if row.startswith('| `'):
            _, name, factory, trial, optional, instructions, _ = row.split('|')
            key = name.strip(' `')
            assert key not in keys and defaults[key] == factory.strip(' `'), key
            assert trial.strip() and optional.strip() and instructions.strip()
            keys.add(key)
    assert {'PUBLIC_DEFAULT', 'ABOUT_PUBLIC', 'THREADS_ENABLED', 'REPLY_CONTEXT_ENABLED', 'HISTORY_ENABLED',
            'TIMEZONE', 'OUTPUT_LOCALE', 'MESSAGE_CONTENT_INTENT', 'REPLY_TO_BOT_ENABLED', 'URL_READ_ENABLED',
            'LOCAL_TOOLS_ENABLED', 'ONEMIN_MODEL_CHECK_ENABLED'} <= keys


def test_english_trial_explicitly_turns_off_both_default_tools():
    defaults = behavior_defaults()
    first_run = (ROOT / 'docs/QUICKSTART.en.md').read_text(encoding='utf-8').split('## 4.')[0]
    for key in ('LOCAL_TOOLS_ENABLED', 'AUTO_SEARCH_TOOL_ENABLED'):
        assert defaults[key] == 'true'
        assert f'`{key}=false`' in first_run
