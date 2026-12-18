"""Narrow installed-package backup acceptance. Never persist Prompt or env values."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

from botmenagerie.setup_backups import create_backup, list_backups
from botmenagerie.setup_model import EnvDocument
import botmenagerie.setup_backups as implementation

report = {'distribution': sys.argv[1], 'checks': [], 'network_runtime_calls': 0}
secret_values = ('fixture-discord-backup-only', 'fixture-api-backup-only', 'unknown-backup-secret', 'unknown-current-secret')
environment = {k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'PATH', 'TEMP', 'TMP', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA') if k in os.environ}
environment.update(PYTHONUTF8='1', PYTHONIOENCODING='utf-8')

def digest(data):
    return hashlib.sha256(data).hexdigest()

with tempfile.TemporaryDirectory(prefix='mena-installed-backup-') as directory:
    root = Path(directory)
    wizard = [sys.executable, '-m', 'botmenagerie.setup_wizard']
    def run(arguments, *, payload=None, expected=0, cli=False):
        console_name = 'botmenagerie.exe' if os.name == 'nt' else 'botmenagerie'
        prefix = [str(Path(sys.executable).with_name(console_name))] if cli else wizard
        command = prefix + arguments + ([] if cli else ['--root', str(root)])
        cp = subprocess.run(command, cwd=root, env=environment, input=payload, capture_output=True,
                            text=True, encoding='utf-8', timeout=35)
        assert cp.returncode == expected, (arguments[0], cp.returncode, 'unexpected command failure')
        output = cp.stdout + cp.stderr
        assert not any(value in output for value in secret_values), arguments[0]
        report['checks'].append({'action': arguments[0], 'expected_exit': expected, 'exit': cp.returncode})
        return cp.stdout

    run(['init', '--apply'], cli=True)
    settings = dict(DISCORD_TOKEN=secret_values[0], API_KEY=secret_values[1], OWNER_USER_ID='303',
                    MODEL='offline-example', UI_LOCALE='zh-TW', BOT_NAME='BackupFixture',
                    GUILDS_JSON=json.dumps([dict(guild_id=101, mode='single', channel_ids=[202],
                                                allow_members=False, allowed_role_id=0)]))
    run(['config-import', '--apply'], payload=json.dumps(settings))
    (root / 'persona.txt').write_bytes(b'original synthetic A\r\n')
    (root / 'B.txt').write_bytes(b'current synthetic B\r\n')
    run(['prompt-edit', '--apply'], payload='changed synthetic A\r\n')
    record_a = json.loads(run(['prompt-backups']).strip())
    name_a = record_a['name']
    assert record_a['target'] == 'persona.txt' and record_a['timestamp_source'] == 'application_utc'
    run(['config-import', '--apply'], payload=json.dumps({'PROMPT_FILE': 'B.txt'}))
    before_b = (root / 'B.txt').read_bytes()
    run(['prompt-restore', '--backup', name_a, '--apply'], expected=2)
    assert (root / 'B.txt').read_bytes() == before_b
    selected = create_backup(root, 'prompt', 'B.txt', b'previous synthetic B\r\n', reason='save')
    legacy = selected.parent / 'prompt-backup-legacy.txt'
    legacy.write_bytes(b'anonymous synthetic version\r\n')
    run(['prompt-restore', '--backup', legacy.name, '--apply'], expected=2)
    before = {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
    local_diff = run(['prompt-backup-preview', '--backup', selected.name])
    assert '-current synthetic B' in local_diff and '+previous synthetic B' in local_diff
    del local_diff
    after = {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
    assert before == after
    run(['prompt-restore', '--backup', selected.name, '--apply'])
    assert (root / 'B.txt').read_bytes() == b'previous synthetic B\r\n'
    undo = next(r for r in list_backups(root, 'prompt') if r.reason == 'restore')
    run(['prompt-restore', '--backup', undo.name, '--apply'])
    assert (root / 'B.txt').read_bytes() == before_b
    for n in range(7):
        create_backup(root, 'prompt', 'B.txt', ('synthetic version '+str(n)).encode(), reason='save')
    recent = [json.loads(line) for line in run(['prompt-backups']).splitlines()]
    complete = [json.loads(line) for line in run(['prompt-backups', '--all']).splitlines()]
    assert len(recent) == 5 and all(r['target'] == 'B.txt' for r in recent)
    assert len(complete) > 5 and legacy.exists() and any(r['name'] == name_a for r in complete)
    current = (root / '.env').read_bytes()
    newline = EnvDocument(current).newline.encode()
    current += b'CUSTOM_REMOVE=unknown-current-secret' + newline
    (root / '.env').write_bytes(current)
    previous = EnvDocument(current).stage({'BOT_NAME': 'PriorBackupFixture'}, allowed={'BOT_NAME'})
    previous = previous.replace(b'CUSTOM_REMOVE=unknown-current-secret' + newline, b'CUSTOM_ADD=unknown-backup-secret' + newline)
    selected_env = create_backup(root, 'env', '.env', previous, reason='save')
    output = run(['config-backup-preview', '--backup', selected_env.name])
    assert 'CUSTOM_ADD' in output and 'CUSTOM_REMOVE' in output and 'BOT_NAME' in output
    del output
    assert (root / '.env').read_bytes() == current
    run(['config-restore', '--backup', selected_env.name, '--apply'])
    assert (root / '.env').read_bytes() == previous
    env_undo = next(r for r in list_backups(root, 'env') if r.reason == 'restore')
    run(['config-restore', '--backup', env_undo.name, '--apply'])
    assert (root / '.env').read_bytes() == current
    report.update(status='PASS', crlf_exact=True, cross_target_refused=True, legacy_refused=True,
                  preview_no_writes=True, env_unknown_values_masked=True, restore_undo_both_kinds=True,
                  default_five_without_deletion=True, installed_module_site_packages='site-packages' in str(implementation.__file__),
                  module_sha256=digest(Path(implementation.__file__).read_bytes()))
    assert report['installed_module_site_packages']
Path(sys.argv[2]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'distribution': report['distribution'], 'status': report['status'], 'subprocess_checks': len(report['checks'])}))
