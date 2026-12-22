"""Local setup UI and headless CLI/TUI; profile adapters contain runtime rules."""
from __future__ import annotations

import argparse
import difflib
import getpass
import hashlib
import json
import os
import tempfile
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from .setup_model import (LIMIT, EnvDocument, FieldError, SetupError, behavior_defaults,
                          field_specs, read_env, save_env, template_bytes)
from .setup_i18n import GUILD_REPAIR
from .setup_state import ROUTES, describe, validation_error
from .setup_persona import draft_persona, effective_prompt, official_name
from .setup_guilds import GuildEditError, read_registry, unique_fields, update_registry
from .setup_prompt import (PromptEditError, read_current, read_replacement_source,
                           write_current, restore_current, validated_text)
from .setup_backups import BackupError, list_backups, read_backup_preview, read_verified_backup


@dataclass(frozen=True)
class Profile:
    template: bytes
    validate: Callable[[dict[str, str], Path], None]
    secret_keys: frozenset[str]
    fixed_name: str | None = None
    prompt_default: str = "persona.txt"
    guild_validator: Callable[[str], object] | None = None
    provider_options: tuple[str, ...] = ()
    mena_defaults: bool = False

    def fields(self):
        return field_specs(self.template, secret_keys=self.secret_keys)


def mena_profile():
    from .config import SUPPORTED
    from .channel_policy import parse_guilds

    def validate(values, root):
        from .config import Config
        from .output import TextNormalizer
        TextNormalizer(Config.from_env(values, root=root))
    return Profile(template_bytes(), validate, frozenset({'API_KEY', 'DISCORD_TOKEN'}),
                   guild_validator=parse_guilds, provider_options=tuple(SUPPORTED), mena_defaults=True)


def _draft_bytes(text):
    try:
        return validated_text(text)
    except PromptEditError as exc:
        raise SetupError(str(exc)) from None


class Session:
    def __init__(self, root: Path, profile: Profile):
        self.root = root
        self.profile = profile
        self.path = root / '.env'
        current = read_env(self.path)
        self.original = current.original if current is not None else None
        self.document = current if current is not None else EnvDocument(profile.template)
        self.fields = {field.key: field for field in profile.fields()}
        self.defaults = behavior_defaults() if profile.mena_defaults else {}
        self.changes = {}
        self._prompt_snapshot = None
        self._prompt_selection = None
        self._needs_prompt_reload = False
        self._backup_reviews = {}

    def initial_value(self, key):
        return self.document.values().get(key, self.defaults.get(key, ''))

    def describe(self, key, locale, draft=None):
        return describe(self, key, locale, self.changes if draft is None else draft)

    def value(self, key):
        return self.changes.get(key, self.initial_value(key))

    def set(self, key, value):
        if key not in self.fields:
            raise SetupError('Unknown setting')
        if self.fields[key].secret and isinstance(value, str) and value.strip() == '[set]':
            raise FieldError(key, ('請輸入憑證或保留原欄，不能匯入遮罩。', 'Provide the credential or omit this field.'))
        if key == 'GUILDS_JSON' and self.profile.guild_validator:
            self._registry(value)
        try:
            self.document.stage({key: value}, allowed=set(self.fields))
        except SetupError:
            raise FieldError(key, ('請填寫單行文字，避免控制字元與 $。', 'Use one line without control characters or $.')) from None
        self.changes[key] = value

    def staged(self):
        return self.document.stage(self.changes, allowed=set(self.fields))

    def preview(self):
        return self.document.changed_keys(self.staged())

    def validate(self):
        try:
            self.profile.validate(EnvDocument(self.staged()).values(), self.root)
        except (ValueError, OSError, ImportError) as exc:
            raise validation_error(self.fields if self.profile.mena_defaults else {}, exc) from None

    def save(self, *, apply=False):
        self.validate()
        result = self.staged()
        backup = save_env(self.path, result, original=self.original, apply=apply)
        if apply:
            self._accept_document(EnvDocument(result))
        return backup

    def _accept_document(self, document):
        key = 'PROMPT_FILE'
        if key in self.fields and self.initial_value(key) != document.values().get(key, self.defaults.get(key, '')):
            self._needs_prompt_reload = True
        self.original = document.original
        self.document = document
        self.changes.clear()

    def configuration_backups(self):
        """Compatibility name inventory; frontends use the richer shared records."""
        try:
            return tuple(record.name for record in list_backups(self.root, 'env'))
        except (OSError, BackupError):
            raise SetupError('Unable to inspect local configuration backups') from None

    def backup_records(self, kind, *, include_all=False):
        if kind not in ('env', 'prompt'):
            raise SetupError('Unknown backup type')
        target = '.env' if kind == 'env' else self.selected_prompt()
        try:
            records = list_backups(self.root, kind)
        except (OSError, BackupError) as exc:
            raise SetupError(str(exc)) from None
        if include_all:
            return records
        return tuple(record for record in records
                     if record.verified and record.target == target)[:5]

    def backup_preview(self, kind, name):
        """Read-only local version comparison; env values never leave this method."""
        if kind not in ('env', 'prompt'):
            raise SetupError('Unknown backup type')
        target = '.env' if kind == 'env' else self._writable_prompt()
        records = self.backup_records(kind, include_all=True)
        record = next((r for r in records if r.name == name), None)
        if record is None:
            raise SetupError('Backup not found')
        try:
            payload = read_backup_preview(self.root, kind, name)
            if kind == 'env':
                current_doc = read_env(self.path)
                current = current_doc.original if current_doc else b''
                before, after = EnvDocument(current).values(), EnvDocument(payload).values()
                changes = {
                    'added': tuple(sorted(after.keys() - before.keys())),
                    'modified': tuple(sorted(k for k in before.keys() & after.keys()
                                             if before[k] != after[k])),
                    'removed': tuple(sorted(before.keys() - after.keys())),
                }
                diff = '\n'.join(label + ': ' + (', '.join(keys) or '(none)')
                                 for label, keys in changes.items())
                diff += '\nAll values are masked, including unknown custom settings.'
            else:
                current = read_replacement_source(self.root, target).encode('utf-8')
                old_text, new_text = current.decode('utf-8'), payload.decode('utf-8')
                changes = {}
                validated_text(new_text)
                old_lines, new_lines = old_text.splitlines(), new_text.splitlines()
                diff = '\n'.join(difflib.unified_diff(old_lines, new_lines,
                    fromfile='current/'+target, tofile='backup/'+target, lineterm=''))
                changes = {'lines_added': 0, 'lines_removed': 0}
                for op, i, j, a, b in difflib.SequenceMatcher(None, old_lines, new_lines).get_opcodes():
                    if op in ('insert', 'replace'):
                        changes['lines_added'] += b-a
                    if op in ('delete', 'replace'):
                        changes['lines_removed'] += j-i
                if not diff:
                    diff = 'No text-line changes; compare byte hashes for newline or encoding differences.'
            problem = None
            try:
                read_verified_backup(self.root, kind, target, name)
            except BackupError as exc:
                problem = str(exc)
            result = {'record': record, 'kind': kind, 'target': target,
                    'current_sha256': hashlib.sha256(current).hexdigest(),
                    'backup_sha256': hashlib.sha256(payload).hexdigest(),
                    'changes': changes, 'diff': diff, 'restorable': problem is None,
                    'problem': problem}
            self._backup_reviews[(kind, name)] = {
                key: result[key] for key in ('target', 'current_sha256', 'backup_sha256')}
            return result
        except (OSError, UnicodeError, BackupError, PromptEditError, ValueError) as exc:
            if isinstance(exc, (BackupError, PromptEditError, SetupError)):
                raise SetupError(str(exc)) from None
            raise SetupError('Unable to preview backup safely') from None

    def _check_backup_review(self, kind, name, target, payload, current):
        review = self._backup_reviews.get((kind, name))
        if review is not None and (review['target'] != target
                or review['backup_sha256'] != hashlib.sha256(payload).hexdigest()
                or review['current_sha256'] != hashlib.sha256(current).hexdigest()):
            raise SetupError('Backup or current version changed since preview')
        return review

    def restore_configuration(self, backup_name, *, apply=False):
        if self.changes:
            raise SetupError('Save or discard staged edits before restoring')
        if (not isinstance(backup_name, str) or not backup_name.startswith('.env.setup-backup-')
                or '/' in backup_name or '\\' in backup_name or len(backup_name) > 160):
            raise SetupError('Invalid configuration backup filename')
        try:
            previous = EnvDocument(read_verified_backup(self.root, 'env', '.env', backup_name))
            now = read_env(self.path)
            self._check_backup_review('env', backup_name, '.env', previous.original,
                                      now.original if now else b'')
            self.profile.validate(previous.values(), self.root)
            result = save_env(self.path, previous.original, original=self.original,
                              apply=apply, reason='restore')
        except (BackupError, SetupError) as exc:
            raise SetupError(str(exc)) from None
        except (OSError, UnicodeError, ValueError):
            raise SetupError('Unable to validate or restore configuration backup') from None
        if apply:
            self._accept_document(previous)
        return result

    def name(self):
        try:
            return official_name(self.profile.fixed_name or self.value('BOT_NAME'))
        except ValueError:
            raise FieldError('BOT_NAME', ('請填 1 到 64 個非控制字元，不可全為空白。',
                                          'Enter 1 to 64 characters without controls or a blank name.')) from None

    def selected_prompt(self):
        if 'PROMPT_FILE' not in self.fields:
            return self.profile.prompt_default
        selected = self.value('PROMPT_FILE').strip()
        if not selected and self.profile.mena_defaults:
            raise FieldError('PROMPT_FILE', ('請指定角色檔。', 'Select a role file.'))
        return selected or self.profile.prompt_default

    def editor_text(self):
        """Never treat a saved blank BOM as an editable or runnable role."""
        source = self._prompt_snapshot or ''
        return source if source.replace('\ufeff', '').strip() else ''

    def read_prompt(self, *, for_edit=False):
        selection = self.selected_prompt()
        try:
            reader = read_replacement_source if for_edit else read_current
            value = reader(self.root, selection)
        except PromptEditError as exc:
            raise SetupError(str(exc)) from None
        self._prompt_snapshot = value
        self._prompt_selection = selection
        self._needs_prompt_reload = False
        return self.editor_text() if for_edit else value

    def discard_prompt_snapshot(self):
        """Invalidated editor state must be reloaded before it can be written."""
        self._prompt_snapshot = self._prompt_selection = None
        self._needs_prompt_reload = True

    def _writable_prompt(self):
        selected = self.selected_prompt()
        current = read_env(self.path)
        if (current.original if current else None) != self.original:
            raise SetupError('Environment changed since import')
        if 'PROMPT_FILE' in self.fields:
            active = self.initial_value('PROMPT_FILE').strip() or self.profile.prompt_default
            if selected != active or self._needs_prompt_reload:
                raise SetupError('Save .env Prompt selection and reload before writing it')
        return selected

    def _replacement_snapshot(self, selection):
        # Pin the source across the confirmation step, even when no usable
        # role could be loaded into the editor.
        if self._prompt_snapshot is None:
            self._prompt_snapshot = read_replacement_source(self.root, selection)
            self._prompt_selection = selection
        return self._prompt_snapshot

    def save_prompt(self, text, *, apply=False):
        selection = self._writable_prompt()
        if self._prompt_selection is not None and self._prompt_selection != selection:
            raise SetupError('Prompt selection changed; reload it before saving')
        try:
            backup = write_current(self.root, selection, text,
                                   expected=self._replacement_snapshot(selection), apply=apply)
        except PromptEditError as exc:
            raise SetupError(str(exc)) from None
        if apply:
            self._prompt_snapshot = text
            self._prompt_selection = selection
        return backup

    def restore_prompt(self, backup_name, *, apply=False):
        selection = self._writable_prompt()
        if self._prompt_selection is not None and self._prompt_selection != selection:
            raise SetupError('Prompt selection changed; reload it before restoring')
        try:
            original = self._replacement_snapshot(selection)
            payload = read_verified_backup(self.root, 'prompt', selection, backup_name)
            current = read_replacement_source(self.root, selection).encode('utf-8')
            self._check_backup_review('prompt', backup_name, selection, payload, current)
            digest = hashlib.sha256(payload).hexdigest()
            backup = restore_current(self.root, selection, backup_name,
                                     expected=original, apply=apply, expected_backup_sha256=digest)
            if not apply:
                self._backup_reviews[('prompt', backup_name)] = {
                    'target': selection, 'current_sha256': hashlib.sha256(current).hexdigest(),
                    'backup_sha256': digest}
        except (PromptEditError, BackupError) as exc:
            raise SetupError(str(exc)) from None
        if apply:
            self.read_prompt()
        return backup

    def export_prompt(self, text):
        # A new file only; never replace a tracked or existing prompt. Both
        # repositories must ignore .env.* in Git and Docker.
        payload = _draft_bytes(text)
        directory = self.root / ".env.private"
        if self.root.is_symlink():
            raise SetupError("Expected regular profile directory")
        try:
            directory.mkdir(mode=0o700, exist_ok=True)
            if directory.is_symlink() or not directory.is_dir():
                raise SetupError("Expected private directory")
            if os.name == "posix" and directory.stat().st_mode & 0o077:
                raise SetupError("Local role settings directory must have mode 0700")
            fd, filename = tempfile.mkstemp(prefix="persona-", suffix=".txt", dir=directory)
            path = Path(filename)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(payload)
                    f.flush()
                    os.fsync(f.fileno())
            except BaseException:
                path.unlink(missing_ok=True)
                raise
            return path.relative_to(self.root)
        except OSError:
            raise SetupError("Unable to save local role settings") from None

    def stage_prompt(self, text):
        """Save edited role text locally and stage its optional selection for .env save."""
        if 'PROMPT_FILE' not in self.fields:
            raise SetupError('This profile does not support prompt activation')
        path = self.export_prompt(text)
        self.set('PROMPT_FILE', path.as_posix())
        return path

    def _registry(self, text):
        if self.profile.guild_validator is None or 'GUILDS_JSON' not in self.fields:
            raise SetupError('This profile does not support structured Discord servers')
        values = self.document.values()
        try:
            entries = read_registry(text, self.profile.guild_validator)
            if ROUTES.intersection(values):
                original = read_registry(values.get('GUILDS_JSON') or '[]', self.profile.guild_validator)
                if not original or not entries:
                    raise FieldError('GUILDS_JSON', (
                        '另有分列路由。請先在設定目錄執行 botmenagerie migrate-guilds 預覽並核對權限。',
                        'Separate routes exist. Run botmenagerie migrate-guilds in the profile directory '
                        'to preview and verify access first.'))
            return entries
        except GuildEditError:
            raise FieldError('GUILDS_JSON', GUILD_REPAIR) from None

    def guild_entries(self):
        return self._registry(self.value('GUILDS_JSON') or '[]')

    def set_guilds(self, text):
        if self.profile.guild_validator is None:
            raise SetupError('This profile does not support structured Discord servers')
        self.set('GUILDS_JSON', text)

    def change_guild(self, *, action, guild_id, mode='single', channel_ids=(),
                     allow_members=True, allowed_role_id=0, channel_id=None):
        self.guild_entries()
        try:
            result = update_registry(self.value('GUILDS_JSON') or '[]',
                                     self.profile.guild_validator, action=action,
                                     guild_id=guild_id, mode=mode,
                                     channel_ids=channel_ids,
                                     allow_members=allow_members,
                                     allowed_role_id=allowed_role_id,
                                     channel_id=channel_id)
        except GuildEditError as exc:
            raise SetupError(str(exc)) from None
        self.set_guilds(result)

    def editor_locale(self):
        if 'UI_LOCALE' not in self.fields:
            return 'zh-TW'
        from .ui import parse_ui_locale
        try:
            return parse_ui_locale(self.value('UI_LOCALE').strip())
        except ValueError:
            raise FieldError('UI_LOCALE', ('請選 zh-TW 或 en。', 'Choose zh-TW or en.')) from None

    def draft(self, *, locale=None, **kwargs):
        language = self.editor_locale() if 'UI_LOCALE' in self.fields else (locale or 'zh-TW')
        try:
            return draft_persona(locale=language, **kwargs)
        except ValueError:
            raise SetupError('Invalid or oversized prompt') from None

    def preview_prompt(self, text):
        selection = self._writable_prompt()
        if self._prompt_selection is not None and self._prompt_selection != selection:
            raise SetupError('Save .env Prompt selection and reload before writing it')
        name = self.name()
        try:
            return effective_prompt(text, name)
        except ValueError:
            raise FieldError('PROMPT_FILE', ('請填非空的 UTF-8 文字，限 64 KiB。',
                                             'Provide nonempty UTF-8 text up to 64 KiB.')) from None



def _server_number(raw, *, optional=False):
    if optional and not raw.strip():
        return None
    try:
        return int(raw.strip())
    except (ValueError, AttributeError):
        raise SetupError('Invalid numeric identifier') from None


def terminal_guilds(session):
    """Stage a structured Discord route; caller controls .env save."""
    rows = session.guild_entries()
    print('Configured Discord servers:', len(rows))
    for index, row in enumerate(rows, 1):
        print(f"{index}: {row['mode']} ({len(row['channel_ids'])} channels)")
    action = input('a = add/update; r = remove; b = back: ').strip().lower()
    if action == 'b':
        return
    if action not in ('a', 'r'):
        raise SetupError('Unknown route action')
    guild_id = _server_number(input('Guild ID: '))
    if action == 'r':
        session.change_guild(action='remove', guild_id=guild_id)
    else:
        mode = input('Mode [single/allowlist/all/denylist]: ').strip().lower()
        channels = input('Channel IDs separated by comma (blank for all): ').strip()
        channel_ids = tuple(_server_number(v) for v in channels.split(',') if v.strip())
        members = input('Allow members [y/N]: ').strip().lower() == 'y'
        role = _server_number(input('Allowed role ID [0]: ').strip() or '0')
        anchor = _server_number(input('Hint channel ID (blank = default): '), optional=True)
        session.change_guild(action='upsert', guild_id=guild_id, mode=mode,
                             channel_ids=channel_ids, allow_members=members,
                             allowed_role_id=role, channel_id=anchor)
    print('Discord server changes staged; use Save to write .env')


def terminal_provider(session):
    """Guide provider/model entry using the same profile's normal keys."""
    if 'PROVIDER' in session.fields:
        print('Supported providers:', ', '.join(session.profile.provider_options))
        provider = input('Provider (blank = unchanged): ').strip()
        if provider:
            if provider not in session.profile.provider_options:
                raise SetupError('Unsupported provider')
            session.set('PROVIDER', provider)
        model = input('Model ID (blank = unchanged): ').strip()
        if model:
            session.set('MODEL', model)
        base_url = input('Base URL (blank = unchanged): ').strip()
        if base_url:
            session.set('BASE_URL', base_url)
        print('For credential changes, edit API_KEY (masked) in the field list.')
    elif 'ONEMIN_MODEL' in session.fields:
        print('Q栗 uses its configured 1min.AI-compatible provider.')
        model = input('Qwen model ID (blank = unchanged): ').strip()
        if model:
            session.set('ONEMIN_MODEL', model)
        print('For credentials, edit ONEMIN_API_KEY (masked) in the field list.')
    else:
        raise SetupError('No provider profile registered')
    print('Provider settings staged; use Validate and Save before next startup')


def _backup_metadata(record):
    return {**asdict(record), 'timestamp_source': record.time_source}


def _print_backup_preview(preview, *, show_prompt_text=False):
    """CLI/TUI comparison; Prompt body requires an explicitly selected local view."""
    safe = {k: v for k, v in preview.items() if k not in ('record', 'diff')}
    safe['record'] = _backup_metadata(preview['record'])
    print(json.dumps(safe, ensure_ascii=False, indent=2))
    if show_prompt_text and preview['kind'] == 'prompt':
        print(preview['diff'])


def terminal_restore(session, kind):
    include_all = False
    target = '.env' if kind == 'env' else session.selected_prompt()
    while True:
        records = session.backup_records(kind, include_all=include_all)
        print('Backups: UTC recorded by application; unknown source/time stays unverified.')
        for i, record in enumerate(records, 1):
            state = ('verified for current target' if record.target == target else 'different target; restore blocked') if record.verified else (
                'invalid metadata/integrity; restore blocked' if record.problem == 'Backup metadata or content is invalid'
                else 'unverified source/time; restore blocked')
            print(f'{i}. {record.created_at or "unverified time"} | {record.kind} | '
                  f'{record.target or "unverified source"} | {record.reason or "unknown reason"} | '
                  f'{state} | {record.name}')
        selected = input('Number or backup filename; a = show all; blank = cancel: ').strip()
        if selected == 'a':
            include_all = True
            continue
        if not selected:
            return
        if selected.isdecimal() and 1 <= int(selected) <= len(records):
            selected = records[int(selected)-1].name
        preview = session.backup_preview(kind, selected)
        _print_backup_preview(preview)
        if kind == 'prompt':
            if input('View local Prompt text diff before deciding? [y/N] ').strip().lower() != 'y':
                return
            print(preview['diff'])
        else:
            print(preview['diff'])
        if not preview['restorable']:
            print(preview['problem'])
            return
        restore = session.restore_configuration if kind == 'env' else session.restore_prompt
        restore(selected, apply=False)
        question = (f'Restore OVER {preview["target"]}? The current file will be backed up first. '
                    'Only valid backups can undo a restore. [y/N] ')
        if input(question).strip().lower() == 'y':
            result = restore(selected, apply=True)
            print('Restored; previous version backed up:', result.name if result else '(unchanged)')
        return


def terminal(session):
    if not sys.stdin.isatty():
        raise SetupError('Interactive setup requires a terminal')
    from .setup_i18n import field_help
    keys = list(session.fields)
    while True:
        print('Local file and draft only. Process variables can override the file at startup.')
        for i, key in enumerate(keys, 1):
            field = session.fields[key]
            value = session.value(key)
            filled = bool(value.strip()) and not value.strip().startswith('replace_')
            state = ('[set]' if filled else '[empty]') if field.secret else (
                '[configured]' if field.kind in ('guilds', 'json') and value else
                value or '[unset]')
            print(f'{i:2}  {key}: {state}  ({session.describe(key, "en")})')
        action = input('Number = edit; g = guilds; r = provider; v = check; s = save; b = restore .env; p = Prompt; q = cancel: ').strip()
        if action == 'q':
            return
        try:
            if action == 'v':
                session.validate()
                print('Configuration valid')
            elif action == 's':
                print('Changed keys:', ', '.join(session.preview()) or '(none)')
                if input('Save to local .env? [y/N] ').lower() == 'y':
                    session.save(apply=True)
                    print('Saved; no service started')
            elif action == 'b':
                terminal_restore(session, 'env')
            elif action == 'g':
                terminal_guilds(session)
            elif action == 'r':
                terminal_provider(session)
            elif action == 'p':
                mode = input('Current Prompt: v = preview locally; e = edit full text; g = guided draft; r = backups/restore; q = cancel: ').strip().lower()
                if mode == 'q':
                    continue
                if mode == 'r':
                    terminal_restore(session, 'prompt')
                    continue
                current = session.read_prompt(for_edit=mode in ('e', 'g'))
                if not current:
                    print('This file has no role text. Enter a valid replacement or cancel.')
                if mode == 'v':
                    print(session.preview_prompt(current))
                    continue
                if mode == 'g':
                    fields = {k: input(k + ': ') for k in ('role', 'tasks', 'tone', 'rules', 'language')}
                    original = session.draft(**fields)
                elif mode == 'e':
                    original = current
                else:
                    raise SetupError('Unknown Prompt editor action')
                print('Current/editor starting text:\n' + original)
                print('Paste replacement lines; .save alone finishes, .cancel aborts.')
                print('Submitting .save immediately keeps the displayed text.')
                edited = []
                while True:
                    line = input()
                    if line == '.cancel':
                        break
                    if line == '.save':
                        final_text = '\n'.join(edited) if edited else original
                        try:
                            session.save_prompt(final_text, apply=False)
                        except SetupError as exc:
                            print(str(exc))
                            choice = input('Enter = keep editing, r = replace text, q = cancel: ').strip().lower()
                            if choice in ('q', '.cancel'):
                                break
                            if choice == 'r':
                                edited.clear()
                            continue
                        if input('Back up and replace current Prompt file? [y/N] ').strip().lower() == 'y':
                            backup = session.save_prompt(final_text, apply=True)
                            print('Current Prompt saved; backup:', backup or '(unchanged)')
                            print('Running bot unchanged until a separate restart/deployment')
                        else:
                            print('No Prompt file changes')
                        break
                    edited.append(line)
            elif action.isdecimal() and 1 <= int(action) <= len(keys):
                key = keys[int(action)-1]
                field = session.fields[key]
                print(field_help(field, 'en'))
                value = getpass.getpass('New value: ') if field.secret else input('New value: ')
                session.set(key, value)
        except SetupError as exc:
            print(str(exc))


def _gui_existing_modal(parent):
    dialog = getattr(parent, '_setup_modal', None)
    if dialog is not None and dialog.winfo_exists():
        dialog.lift()
        dialog.focus_lastfor().focus_set()
        return True
    return False


def _gui_wait_modal(dialog, parent, focus):
    """Show one centered, bounded dialog without a flash at the screen origin."""
    dialog.update_idletasks()
    width = max(dialog.winfo_reqwidth(), dialog.minsize()[0])
    height = max(dialog.winfo_reqheight(), dialog.minsize()[1])
    screen_x, screen_y = parent.winfo_vrootx(), parent.winfo_vrooty()
    screen_width, screen_height = parent.winfo_vrootwidth(), parent.winfo_vrootheight()
    x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
    x = max(screen_x, min(x, screen_x + screen_width - width - 12))
    y = max(screen_y, min(y, screen_y + screen_height - height - 40))
    dialog.geometry(f'{width}x{height}+{x}+{y}')
    parent._setup_modal = dialog
    try:
        dialog.deiconify()
        dialog.wait_visibility()
        dialog.grab_set()
        focus.focus_set()
        dialog.wait_window()
    finally:
        if getattr(parent, '_setup_modal', None) is dialog:
            parent._setup_modal = None


def _gui_confirm(parent, title, message, locale):
    """Localized app buttons, independent of the Windows display language."""
    import tkinter as tk
    from tkinter import ttk
    from .setup_i18n import text
    if _gui_existing_modal(parent):
        return False
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.title(title)
    dialog.transient(parent)
    dialog.resizable(False, False)
    result = [False]
    ttk.Label(dialog, text=message, wraplength=400, padding=14, justify='left').pack(fill='x')
    buttons = ttk.Frame(dialog, padding=(14, 0, 14, 14))
    buttons.pack(fill='x')
    def finish(value):
        result[0] = value
        dialog.destroy()
    cancel = ttk.Button(buttons, text=text('cancel', locale), command=lambda: finish(False))
    cancel.pack(side='right')
    ttk.Button(buttons, text=text('yes', locale), command=lambda: finish(True)).pack(side='right', padx=8)
    dialog.protocol('WM_DELETE_WINDOW', lambda: finish(False))
    dialog.bind('<Escape>', lambda e: finish(False))
    _gui_wait_modal(dialog, parent, cancel)
    return result[0]


def _gui_backup_choice(parent, title, names, locale, *, session=None, kind=None):
    if session is not None:
        return _gui_backup_browser(parent, title, session, kind, locale)
    import tkinter as tk
    from tkinter import ttk
    from .setup_i18n import text
    if _gui_existing_modal(parent):
        return None
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.title(title)
    dialog.transient(parent)
    dialog.minsize(380, 140)
    result = [None]
    ttk.Label(dialog, text=text('choose_backup', locale), wraplength=410,
              padding=12, justify='left').pack(fill='x')
    choice = tk.StringVar(value=names[0])
    combo = ttk.Combobox(dialog, textvariable=choice, values=names, state='readonly', width=48)
    combo.pack(fill='x', padx=12)
    buttons = ttk.Frame(dialog, padding=12)
    buttons.pack(fill='x')
    def finish(value):
        result[0] = value
        dialog.destroy()
    ttk.Button(buttons, text=text('cancel', locale), command=lambda: finish(None)).pack(side='right')
    ttk.Button(buttons, text=text('yes', locale), command=lambda: finish(choice.get())).pack(side='right', padx=8)
    dialog.protocol('WM_DELETE_WINDOW', lambda: finish(None))
    dialog.bind('<Escape>', lambda e: finish(None))
    _gui_wait_modal(dialog, parent, combo)
    return result[0]


def _gui_backup_browser(parent, title, session, kind, locale):
    """Local-only comparison with explicit review before a restore can be selected."""
    import tkinter as tk
    from tkinter import ttk
    from .setup_i18n import text, error_message
    if _gui_existing_modal(parent):
        return None
    t = lambda key, **v: text(key, locale, **v)
    target = '.env' if kind == 'env' else session._writable_prompt()
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.title(title)
    dialog.transient(parent)
    dialog.geometry('840x580')
    dialog.minsize(560, 440)
    # Reserve the action row before allocating space to variable-height content.
    # Font metrics and wrapped metadata may grow the content, never the footer.
    dialog.rowconfigure(0, weight=1)
    dialog.columnconfigure(0, weight=1)
    viewport = ttk.Frame(dialog)
    viewport.grid(row=0, column=0, sticky='nsew')
    content, canvas, bind_scroll, reveal = _scroll_form(
        viewport, independent_scroll=(ttk.Treeview, ttk.Scrollbar))
    content.configure(padding=0)
    result, records, reviewed = [None], {}, [None]
    header = ttk.Frame(content, padding=10)
    header.pack(fill='x')
    header_labels = []
    for key, values in (('backup_target', {'target': target}), ('backup_undo', {}), ('backup_clock', {})):
        label = ttk.Label(header, text=t(key, **values), wraplength=720, justify='left')
        label.pack(anchor='w', fill='x', pady=(0 if not header_labels else 4, 0))
        header_labels.append(label)
    all_var = tk.BooleanVar(value=False)
    more = ttk.Checkbutton(header, text=t('backup_show_all'), variable=all_var)
    more.pack(anchor='w', pady=(6, 0))
    table = ttk.Frame(content, padding=(10, 0))
    table.pack(fill='x')
    columns = ('created', 'kind', 'target', 'reason', 'state')
    tree = ttk.Treeview(table, columns=columns, show='headings', height=5, selectmode='browse')
    for col, width in zip(columns, (185, 75, 180, 125, 180)):
        tree.heading(col, text=t('backup_col_'+col))
        tree.column(col, width=width, minwidth=65, stretch=col in ('target', 'state'))
    ys = ttk.Scrollbar(table, orient='vertical', command=tree.yview)
    xs = ttk.Scrollbar(table, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    tree.grid(row=0, column=0, sticky='nsew')
    ys.grid(row=0, column=1, sticky='ns')
    xs.grid(row=1, column=0, sticky='ew')
    table.columnconfigure(0, weight=1)
    details = tk.StringVar(value=t('backup_pick_preview'))
    detail_label = ttk.Label(content, textvariable=details, wraplength=780, justify='left', padding=(10, 6))
    detail_label.pack(fill='x')
    body = ttk.Frame(content, padding=(10, 0))
    body.pack(fill='both', expand=True)
    view = tk.Text(body, wrap='none', height=8, state='disabled')
    vy = ttk.Scrollbar(body, orient='vertical', command=view.yview)
    vx = ttk.Scrollbar(body, orient='horizontal', command=view.xview)
    view.configure(yscrollcommand=vy.set, xscrollcommand=vx.set)
    view.grid(row=0, column=0, sticky='nsew')
    vy.grid(row=0, column=1, sticky='ns')
    vx.grid(row=1, column=0, sticky='ew')
    body.rowconfigure(0, weight=1)
    body.columnconfigure(0, weight=1)
    status = tk.StringVar()
    status_label = ttk.Label(content, textvariable=status, wraplength=780, justify='left', padding=(10, 5))
    status_label.pack(fill='x')
    buttons = ttk.Frame(dialog, padding=10)
    buttons.grid(row=1, column=0, sticky='ew')
    def render(value):
        view.configure(state='normal')
        view.delete('1.0', 'end')
        view.insert('1.0', value)
        view.configure(state='disabled')
    def invalidate(_event=None):
        reviewed[0] = None
        restore_button.configure(state='disabled')
        details.set(t('backup_pick_preview'))
        status.set('')
        render('')
    def reload():
        invalidate()
        tree.delete(*tree.get_children())
        records.clear()
        for index, record in enumerate(session.backup_records(kind, include_all=all_var.get())):
            ident = str(index)
            records[ident] = record
            state = t('backup_verified') if record.verified and record.target == target else (
                t('backup_other_target') if record.verified else t('backup_invalid')
                if record.problem == 'Backup metadata or content is invalid' else t('backup_unverified'))
            tree.insert('', 'end', iid=ident, values=(record.created_at or t('backup_unknown'),
                t('backup_kind_'+record.kind), record.target or t('backup_unknown'),
                t('backup_reason_'+record.reason) if record.reason in ('save', 'restore') else t('backup_unknown'), state))
        if records:
            first = next(iter(records))
            tree.selection_set(first)
            tree.focus(first)
        else:
            status.set(t('backup_empty'))
    def preview():
        selected = tree.selection()
        if not selected:
            status.set(t('backup_pick_preview'))
            reveal(status_label)
            return
        try:
            comparison = session.backup_preview(kind, records[selected[0]].name)
            reviewed[0] = comparison
            details.set(t('backup_versions', target=comparison['target'], name=comparison['record'].name,
                current=comparison['current_sha256'][:16], backup=comparison['backup_sha256'][:16]))
            if kind == 'env':
                rendered = '\n'.join(t('backup_keys_'+key)+': '+(', '.join(value) or t('none'))
                                     for key, value in comparison['changes'].items())
                rendered += '\n\n'+t('backup_masked')
            else:
                rendered = comparison['diff']
                if rendered.startswith('--- current/'):
                    rendered = rendered.replace('--- current/', '--- '+t('backup_current')+'/', 1).replace(
                        '+++ backup/', '+++ '+t('backup_version')+'/', 1)
                elif not rendered.startswith('--- '):
                    rendered = t('backup_same_lines')
            render(rendered)
            restore_button.configure(state='normal' if comparison['restorable'] else 'disabled')
            status.set(t('backup_reviewed') if comparison['restorable'] else error_message(comparison['problem'], locale))
            reveal(view if comparison['restorable'] else status_label)
        except SetupError as exc:
            invalidate()
            status.set(error_message(exc, locale))
            reveal(status_label)
    def select_restore():
        comparison = reviewed[0]
        if comparison is None or not comparison['restorable']:
            return
        # Recheck both viewed versions immediately before leaving the chooser.
        restore = session.restore_configuration if kind == 'env' else session.restore_prompt
        try:
            restore(comparison['record'].name, apply=False)
        except SetupError as exc:
            invalidate()
            status.set(error_message(exc, locale))
            reveal(status_label)
            return
        result[0] = comparison['record'].name
        dialog.destroy()
    ttk.Button(buttons, text=t('cancel'), command=dialog.destroy).pack(side='right')
    restore_button = ttk.Button(buttons, text=t('backup_continue'), command=select_restore, state='disabled')
    restore_button.pack(side='right', padx=8)
    ttk.Button(buttons, text=t('backup_view_diff'), command=preview).pack(side='left')
    tree.bind('<<TreeviewSelect>>', invalidate)
    more.configure(command=reload)
    def reflow(event):
        width = max(1, event.width-20)
        detail_label.configure(wraplength=width)
        status_label.configure(wraplength=width)
        for label in header_labels:
            label.configure(wraplength=width)
    canvas.bind('<Configure>', reflow, add='+')
    bind_scroll(content)
    def bind_focus(widget):
        widget.bind('<FocusIn>', reveal, add='+')
        for child in widget.winfo_children():
            bind_focus(child)
    bind_focus(content)
    dialog.protocol('WM_DELETE_WINDOW', dialog.destroy)
    dialog.bind('<Escape>', lambda event: dialog.destroy())
    reload()
    _gui_wait_modal(dialog, parent, tree)
    return result[0]


def _scroll_form(parent, *, independent_scroll=()):
    """Native scrollbars, wheel scrolling and focus reveal for long forms."""
    import tkinter as tk
    from tkinter import ttk
    canvas = tk.Canvas(parent, highlightthickness=0)
    bar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    form = ttk.Frame(canvas, padding=8)
    window = canvas.create_window((0, 0), window=form, anchor='nw')
    form.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda e: canvas.itemconfigure(window, width=e.width))
    def wheel(event):
        # Preserve native scrolling in nested controls; callers may add a table.
        if isinstance(event.widget, (ttk.Combobox, tk.Text, *independent_scroll)):
            return
        units = -1 if getattr(event, 'num', 0) == 4 else 1 if getattr(event, 'num', 0) == 5 else -int(event.delta / 120 or (1 if event.delta > 0 else -1))
        canvas.yview_scroll(units * 3, 'units')
        return 'break'
    def bind_children(widget):
        widget.bind('<MouseWheel>', wheel, add='+')
        widget.bind('<Button-4>', wheel, add='+')
        widget.bind('<Button-5>', wheel, add='+')
        for child in widget.winfo_children():
            bind_children(child)
    def reveal(event):
        canvas.update_idletasks()
        widget = getattr(event, 'widget', event)
        y = widget.winfo_rooty() - form.winfo_rooty()
        visible_top = canvas.canvasy(0)
        height = canvas.winfo_height()
        if y < visible_top or y + widget.winfo_height() > visible_top + height:
            canvas.yview_moveto(max(0, y - 30) / max(1, form.winfo_height()))
    return form, canvas, bind_children, reveal


def desktop_guilds(session, root, variable, status, locale=None):
    """Manage guild policies locally; commit to .env only via main Save."""
    import tkinter as tk
    from tkinter import ttk
    from .setup_i18n import text, error_message
    locale = locale or ('en' if session.value('UI_LOCALE').strip().lower() == 'en' else 'zh-TW')
    t = lambda key, **v: text(key, locale, **v)
    try:
        session.guild_entries()
        if variable.get() != session.value('GUILDS_JSON'):
            session.set_guilds(variable.get())
    except SetupError as exc:
        status.set(error_message(exc, locale))
        return
    dialog = tk.Toplevel(root)
    dialog.title(t('guild_title'))
    dialog.transient(root)
    dialog.geometry('610x520')
    dialog.minsize(440, 320)
    buttons = ttk.Frame(dialog, padding=10)
    buttons.pack(side='bottom', fill='x')
    body = ttk.Frame(dialog)
    body.pack(fill='both', expand=True)
    frame, canvas, bind_scroll, reveal = _scroll_form(body)
    tree = ttk.Treeview(frame, columns=('guild_id', 'mode', 'channels', 'members'), show='headings', height=5)
    for col in ('guild_id', 'mode', 'channels', 'members'):
        tree.heading(col, text=t(col))
        tree.column(col, width=90, minwidth=55)
    tree.pack(fill='x')
    entries = []
    form = ttk.Frame(frame)
    form.pack(fill='x', pady=(8, 0))
    values = {}
    for index, key in enumerate(('guild_id', 'mode', 'channel_ids', 'allow_members', 'allowed_role_id', 'channel_id')):
        ttk.Label(form, text=t(key), wraplength=180, justify='left').grid(row=index, column=0, sticky='w', pady=4)
        var = tk.StringVar()
        values[key] = var
        if key == 'mode':
            control = ttk.Combobox(form, textvariable=var, values=('single', 'allowlist', 'all', 'denylist'), state='readonly')
            var.set('single')
        elif key == 'allow_members':
            control = ttk.Combobox(form, textvariable=var, values=('true', 'false'), state='readonly')
            var.set('false')
        else:
            control = ttk.Entry(form, textvariable=var)
        control.grid(row=index, column=1, sticky='ew', padx=(10, 0), pady=4)
        control.bind('<FocusIn>', reveal, add='+')
    form.columnconfigure(1, weight=1)
    local_status = tk.StringVar()
    ttk.Label(frame, textvariable=local_status, wraplength=390, justify='left').pack(fill='x', pady=8)
    def refresh():
        nonlocal entries
        entries = session.guild_entries()
        tree.delete(*tree.get_children())
        for index, item in enumerate(entries):
            tree.insert('', 'end', iid=str(index), values=(str(item['guild_id']), item['mode'],
                len(item['channel_ids']), t('member_yes' if item['allow_members'] else 'member_no')))
    def select(_event=None):
        selected = tree.selection()
        if not selected:
            return
        item = entries[int(selected[0])]
        for key, var in values.items():
            content = item.get(key, '')
            if key == 'channel_ids':
                content = ','.join(map(str, content))
            elif key == 'allow_members':
                content = 'true' if content else 'false'
            var.set(str(content))
    tree.bind('<<TreeviewSelect>>', select)
    def mutate(action):
        try:
            gid = _server_number(values['guild_id'].get())
            if action == 'remove':
                if not _gui_confirm(dialog, t('confirm'), t('remove_guild_confirm'), locale):
                    return
                session.change_guild(action='remove', guild_id=gid)
            else:
                ids = tuple(_server_number(v) for v in values['channel_ids'].get().split(',') if v.strip())
                session.change_guild(action='upsert', guild_id=gid, mode=values['mode'].get(), channel_ids=ids,
                    allow_members=values['allow_members'].get() == 'true',
                    allowed_role_id=_server_number(values['allowed_role_id'].get().strip() or '0'),
                    channel_id=_server_number(values['channel_id'].get(), optional=True))
            variable.set(session.value('GUILDS_JSON'))
            refresh()
            local_status.set(t('guild_staged'))
            status.set(t('guild_staged'))
        except SetupError as exc:
            local_status.set(error_message(exc, locale))
            status.set(error_message(exc, locale))
    ttk.Button(buttons, text=t('stage_guild'), command=lambda: mutate('upsert')).grid(row=0, column=0, sticky='ew', padx=2)
    ttk.Button(buttons, text=t('remove_guild'), command=lambda: mutate('remove')).grid(row=0, column=1, sticky='ew', padx=2)
    ttk.Button(buttons, text=t('done'), command=dialog.destroy).grid(row=1, column=0, columnspan=2, sticky='ew', pady=(6, 0))
    buttons.columnconfigure((0, 1), weight=1)
    refresh()
    bind_scroll(frame)


def desktop(session):
    from .setup_i18n import LANGUAGES, text, section, field_help, error_message
    locale = 'en' if session.value('UI_LOCALE').strip().lower() == 'en' else 'zh-TW'
    t = lambda key, **v: text(key, locale, **v)
    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except Exception:
        raise SetupError(t('no_desktop')) from None
    root.geometry('780x660')
    root.minsize(440, 360)
    bindings = []
    widgets = {}
    controls, states = {}, {}
    status = tk.StringVar()
    def label(parent, key, **options):
        widget = ttk.Label(parent, text=t(key), **options)
        bindings.append(lambda w=widget, k=key: w.configure(text=t(k)))
        return widget
    def button(parent, key, command):
        widget = ttk.Button(parent, text=t(key), command=command)
        bindings.append(lambda w=widget, k=key: w.configure(text=t(k)))
        return widget
    header = ttk.Frame(root, padding=(12, 8))
    header.pack(fill='x')
    ttk.Label(header, text='語言 / Language').grid(row=0, column=0, sticky='w')
    language = tk.StringVar(value=next(k for k, v in LANGUAGES.items() if v == locale))
    language_box = ttk.Combobox(header, textvariable=language, values=tuple(LANGUAGES), state='readonly', width=15)
    language_box.grid(row=0, column=1, sticky='e')
    label(header, 'category').grid(row=1, column=0, sticky='w', pady=(6, 0))
    category = tk.StringVar()
    category_box = ttk.Combobox(header, textvariable=category, state='readonly')
    category_box.grid(row=1, column=1, sticky='ew', pady=(6, 0))
    header.columnconfigure(1, weight=1)
    label(header, 'file_scope', wraplength=360, justify='left').grid(
        row=2, column=0, columnspan=2, sticky='w', pady=(4, 0))
    footer = ttk.Frame(root, padding=8)
    footer.pack(side='bottom', fill='x')
    status_label = ttk.Label(footer, textvariable=status, wraplength=400, justify='left')
    status_label.pack(fill='x', pady=(0, 5))
    actions = ttk.Frame(footer)
    actions.pack(fill='x')
    # The category selector and Ctrl+Tab work at widths where translated tabs overflow.
    style = ttk.Style(root)
    style.layout('Categories.TNotebook.Tab', [])
    book = ttk.Notebook(root, style='Categories.TNotebook')
    book.enable_traversal()
    book.pack(fill='both', expand=True, padx=12, pady=(0, 4))
    sections, tabs, forms = {}, [], []
    for field in session.fields.values():
        if field.section not in sections:
            page = ttk.Frame(book)
            book.add(page, text=section(field.section, locale))
            form, canvas, bind_scroll, reveal = _scroll_form(page)
            sections[field.section] = (form, reveal)
            tabs.append((page, field.section))
            forms.append((form, bind_scroll))
        form, reveal = sections[field.section]
        ttk.Label(form, text=field.key, font='TkFixedFont').pack(anchor='w', pady=(12, 4))
        var = tk.StringVar(value=session.value(field.key))
        if field.key == 'UI_LOCALE':
            widget = ttk.Combobox(form, textvariable=var, values=('zh-TW', 'en'), state='readonly')
            widget.bind('<<ComboboxSelected>>', lambda e, v=var: change_locale(v.get()))
        elif field.kind == 'boolean':
            widget = ttk.Combobox(form, textvariable=var, values=('true', 'false'), state='readonly')
        elif field.key == 'PROVIDER' and session.profile.provider_options:
            widget = ttk.Combobox(form, textvariable=var, values=session.profile.provider_options, state='readonly')
        elif field.kind == 'guilds' and session.profile.guild_validator:
            row = ttk.Frame(form)
            row.pack(fill='x')
            widget = ttk.Entry(row, textvariable=var, state='readonly')
            widget.pack(side='left', fill='x', expand=True)
            button(row, 'edit_servers', lambda v=var: desktop_guilds(session, root, v, status, locale)).pack(side='left')
        else:
            widget = ttk.Entry(form, textvariable=var, show='*' if field.secret else '')
        if not (field.kind == 'guilds' and session.profile.guild_validator):
            widget.pack(fill='x')
        widget.bind('<FocusIn>', reveal, add='+')
        controls[field.key] = (page, widget, reveal)
        state = ttk.Label(form, wraplength=360, justify='left')
        state.pack(fill='x', pady=(4, 0))
        states[field.key] = state
        help_label = ttk.Label(form, text=field_help(field, locale), wraplength=360, justify='left')
        help_label.pack(fill='x')
        bindings.append(lambda w=help_label, f=field: w.configure(text=field_help(f, locale)))
        if field.key in ('PROVIDER', 'ONEMIN_MODEL'):
            label(form, 'provider_help' if field.key == 'PROVIDER' else 'qli_provider_help', wraplength=360, justify='left').pack(fill='x')
        widgets[field.key] = var

    pending = None

    def refresh_states():
        nonlocal pending
        pending = None
        draft = {key: var.get() for key, var in widgets.items()}
        for key, state in states.items():
            detail = session.describe(key, locale, draft)
            if detail != state.cget('text'):
                state.configure(text=detail)

    def schedule_states(*_):
        nonlocal pending
        if pending is None:
            pending = root.after_idle(refresh_states)

    for var in widgets.values():
        var.trace_add('write', schedule_states)

    prompt_page = ttk.Frame(book)
    book.add(prompt_page, text=t('prompt'))
    tabs.append((prompt_page, None))
    form, canvas, bind_scroll, reveal = _scroll_form(prompt_page)
    prompt_warning = label(form, 'prompt_not_loaded', wraplength=360, justify='left')
    editor = tk.Text(form, wrap='word', height=9, undo=True)
    editor.pack(fill='x')
    editor.bind('<FocusIn>', reveal, add='+')
    fields = {}
    for key in ('role', 'tasks', 'tone', 'rules', 'language'):
        row = ttk.Frame(form)
        row.pack(fill='x', pady=2)
        label(row, key, width=18).pack(side='left')
        var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=var)
        entry.pack(side='left', fill='x', expand=True)
        entry.bind('<FocusIn>', reveal, add='+')
        fields[key] = var
    tools = ttk.Frame(form)
    tools.pack(fill='x', pady=6)
    def collect():
        for key, var in widgets.items():
            if var.get() != session.value(key):
                session.set(key, var.get())
        # Returning a field to its original value must not leave a phantom edit
        # that later blocks configuration restoration.
        for key in tuple(session.changes):
            if session.changes[key] == session.initial_value(key):
                del session.changes[key]
    def prompt_dirty():
        return editor.get('1.0', 'end-1c') != session.editor_text()
    def confirm(key, **values):
        return _gui_confirm(root, t('confirm'), t(key, **values), locale)
    def focus_field(key):
        if key in controls:
            page, control, scroll = controls[key]
            book.select(page)
            root.update_idletasks()
            control.focus_set()
            scroll(control)
    def fail(exc):
        status.set(error_message(exc, locale))
        if isinstance(exc, FieldError):
            focus_field(exc.key)
    def set_editor(value):
        editor.delete('1.0', 'end')
        editor.insert('1.0', value)
    prompt_buttons = {}
    def replace_editor(value):
        # Undo must never bring text from a previous target into the new one.
        editor.configure(state='normal')
        set_editor(value or '')
        editor.edit_reset()
        state = 'disabled' if value is None else 'normal'
        editor.configure(state=state)
        for key, action in prompt_buttons.items():
            if key != 'reload':
                action.configure(state=state)
        if value is None:
            prompt_warning.pack(before=editor, fill='x', pady=(0, 4))
        else:
            prompt_warning.pack_forget()
    def draft():
        try:
            if prompt_dirty() and not confirm('replace_draft'):
                return
            set_editor(session.draft(**{k: v.get() for k, v in fields.items()}, locale=locale))
        except ValueError as exc:
            fail(exc)
    def load_prompt(ask=True, *, restored=None):
        try:
            if ask and prompt_dirty() and not confirm('discard_prompt'):
                return
            collect()
            replace_editor(session.read_prompt())
            status.set(restored or t('loaded'))
        except SetupError as exc:
            if restored is None:
                fail(exc)
                return
            # The file was restored, but its role could not be opened safely.
            # Invalidate only this failed reload. An unrelated configuration
            # restore must not block a reviewed backup for an unchanged role.
            session.discard_prompt_snapshot()
            replace_editor(None)
            status.set(restored + '\n' + t('prompt_not_loaded') + ' ' + error_message(exc, locale))
            focus_field('PROMPT_FILE')
    def save_prompt():
        try:
            collect()
            value = editor.get('1.0', 'end-1c')
            session.save_prompt(value, apply=False)
            if confirm('replace_prompt'):
                backup = session.save_prompt(value, apply=True)
                status.set(t('prompt_saved', backup=backup or t('unchanged')))
        except SetupError as exc:
            fail(exc)
    def preview():
        try:
            collect()
            rendered = session.preview_prompt(editor.get('1.0', 'end-1c'))
        except SetupError as exc:
            fail(exc)
            return
        dialog = tk.Toplevel(root)
        dialog.title(t('preview'))
        dialog.transient(root)
        dialog.geometry('600x440')
        view = tk.Text(dialog, wrap='word')
        scroll = ttk.Scrollbar(dialog, command=view.yview)
        view.configure(yscrollcommand=scroll.set)
        ttk.Button(dialog, text=t('close'), command=dialog.destroy).pack(side='bottom', fill='x')
        scroll.pack(side='right', fill='y')
        view.pack(fill='both', expand=True)
        view.insert('1.0', rendered)
        view.configure(state='disabled')
    def restore_prompt():
        try:
            collect()
            if prompt_dirty():
                raise SetupError('Save or discard unsaved edits before restoring')
            names = tuple(record.name for record in session.backup_records('prompt', include_all=True))
            if not names:
                status.set(t('no_prompt_backups'))
                return
            filename = _gui_backup_choice(root, t('restore_prompt'), names, locale, session=session, kind='prompt')
            if filename:
                session.restore_prompt(filename, apply=False)
                review = session._backup_reviews.get(('prompt', filename))
                if confirm('backup_apply_confirm', target=session.selected_prompt(),
                           current=review['current_sha256'][:16] if review else t('backup_current'),
                           backup=review['backup_sha256'][:16] if review else t('backup_version')):
                    backup = session.restore_prompt(filename, apply=True)
                    replace_editor(session._prompt_snapshot)
                    status.set(t('prompt_restored', backup=backup or t('unchanged')))
        except (SetupError, OSError) as exc:
            fail(exc)
    def export():
        try:
            path = session.export_prompt(editor.get('1.0', 'end-1c'))
            status.set(t('draft_exported', path=path))
        except SetupError as exc:
            fail(exc)
    for index, (key, command) in enumerate((('draft', draft), ('reload', load_prompt), ('preview', preview),
            ('save_prompt', save_prompt), ('restore_prompt', restore_prompt), ('export', export))):
        prompt_buttons[key] = button(tools, key, command)
        prompt_buttons[key].grid(row=index // 2, column=index % 2, sticky='ew', padx=2, pady=2)
    tools.columnconfigure((0, 1), weight=1)
    def translate():
        product = session.profile.fixed_name or 'BotMenagerie'
        root.title(t('fixed_title' if session.profile.fixed_name else 'title', product=product))
        for update in bindings:
            update()
        names = [section(name, locale) if name is not None else t('prompt') for _, name in tabs]
        for (page, _), name in zip(tabs, names):
            book.tab(page, text=name)
        category_box.configure(values=names)
        category.set(names[book.index(book.select())])
        schedule_states()
    def display_locale(code):
        nonlocal locale
        locale = code
        language.set(next(k for k, v in LANGUAGES.items() if v == code))
        translate()
    def change_locale(code):
        # Only a user's language selection stages a change to the file.
        if 'UI_LOCALE' in widgets:
            widgets['UI_LOCALE'].set(code)
            if code != session.value('UI_LOCALE'):
                session.set('UI_LOCALE', code)
        display_locale(code)
        status.set(t('language_pending' if 'UI_LOCALE' in widgets else 'language_transient'))
    language_box.bind('<<ComboboxSelected>>', lambda e: change_locale(LANGUAGES[language.get()]))
    def select_category(_event=None):
        book.select(category_box.current())
    category_box.bind('<<ComboboxSelected>>', select_category)
    book.bind('<<NotebookTabChanged>>', lambda e: category_box.current(book.index(book.select())))
    def perform(save=False):
        try:
            collect()
            session.validate()
            if save and confirm('save_env_confirm', keys=', '.join(session.preview()) or t('none')):
                session.save(apply=True)
                schedule_states()
                status.set(t('saved'))
            elif not save:
                status.set(t('valid'))
        except SetupError as exc:
            fail(exc)
    def restore_configuration():
        try:
            collect()
            if (any(var.get() != session.value(key) for key, var in widgets.items())
                    or session.preview() or prompt_dirty()):
                raise SetupError('Save or discard unsaved edits before restoring')
            names = session.configuration_backups()
            if not names:
                status.set(t('no_env_backups'))
                return
            filename = _gui_backup_choice(root, t('restore_env'), names, locale, session=session, kind='env')
            if filename:
                session.restore_configuration(filename, apply=False)
                review = session._backup_reviews.get(('env', filename))
                if confirm('backup_apply_confirm', target='.env',
                           current=review['current_sha256'][:16] if review else t('backup_current'),
                           backup=review['backup_sha256'][:16] if review else t('backup_version')):
                    backup = session.restore_configuration(filename, apply=True)
                    for key, var in widgets.items():
                        var.set(session.value(key))
                    restored_locale = 'en' if session.value('UI_LOCALE').strip().lower() == 'en' else 'zh-TW'
                    display_locale(restored_locale)
                    restored = t('env_restored', backup=backup.name if backup else t('unchanged'))
                    load_prompt(ask=False, restored=restored)
        except SetupError as exc:
            fail(exc)
    def close():
        dirty = (any(var.get() != session.initial_value(key) for key, var in widgets.items())
                 or bool(session.preview()) or prompt_dirty())
        if not dirty or confirm('discard_close'):
            root.destroy()

    def cancel_refresh(event):
        if event.widget is root and pending is not None:
            root.after_cancel(pending)

    root.bind('<Destroy>', cancel_refresh, add='+')
    for index, (key, command) in enumerate((('restore_env', restore_configuration), ('save', lambda: perform(True)), ('validate', perform))):
        button(actions, key, command).grid(row=0, column=index, sticky='ew', padx=2)
        actions.columnconfigure(index, weight=1)
    for form, bind_scroll in forms + [(form, bind_scroll)]:
        bind_scroll(form)
    # Reflow long help text at the real viewport width, including Traditional Chinese.
    def resize(event):
        if event.widget is root:
            width = max(260, root.winfo_width() - 65)
            status_label.configure(wraplength=width)
            for widget in root.winfo_children():
                reflow(widget, width)
    def reflow(widget, width):
        if isinstance(widget, tk.Toplevel):
            return
        if isinstance(widget, ttk.Label) and int(widget.cget('wraplength') or 0):
            widget.configure(wraplength=width)
        for child in widget.winfo_children():
            reflow(child, width)
    root.bind('<Configure>', resize, add='+')
    root.protocol('WM_DELETE_WINDOW', close)
    translate()
    load_prompt(ask=False)
    root.mainloop()



def main(argv=None, *, profile=None):
    parser = argparse.ArgumentParser(description='Local configuration editor')
    parser.add_argument('action', choices=('gui', 'tui', 'list', 'check', 'set', 'init', 'config-export', 'config-import', 'config-backups', 'config-backup-preview', 'config-restore', 'prompt-backups', 'prompt-backup-preview', 'prompt-generate', 'prompt-draft', 'prompt-show', 'prompt-preview', 'prompt-edit', 'prompt-restore', 'guild-list', 'guild-import', 'provider-guide'))
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--key')
    parser.add_argument('--backup', help='Backup filename under local .env.private/prompt-backups')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--all', action='store_true', help='Include older, unverified and other-target backups')
    parser.add_argument('--details', action='store_true', help='Show backup metadata instead of names only')
    parser.add_argument('--stdin-value', action='store_true',
                        help='With set: read the value from stdin without a shell argument')
    parser.add_argument('--activate', action='store_true',
                        help='With prompt-draft --apply: select a local role settings file in .env')
    args = parser.parse_args(argv)
    try:
        if args.activate and (args.action != 'prompt-draft' or not args.apply):
            raise SetupError('--activate requires prompt-draft --apply')
        if args.stdin_value and args.action != 'set':
            raise SetupError('--stdin-value requires set')
        session = Session(args.root, profile or mena_profile())
        if args.action == 'gui':
            desktop(session)
        elif args.action == 'tui':
            terminal(session)
        elif args.action == 'list':
            for key, field in session.fields.items():
                # Never print values, even unknown keys that may be secrets.
                raw = session.document.values().get(key, '').strip() if session.original is not None else ''
                print(key, '[set]' if raw and not raw.startswith('replace_') else '[unset]')
        elif args.action == 'check':
            session.validate()
            print('Configuration valid (local file only, process overrides excluded)')
        elif args.action == 'config-export':
            values = session.document.values()
            print(json.dumps({key: ('[set]' if session.fields[key].secret and values.get(key)
                                    else '' if session.fields[key].secret else session.initial_value(key))
                              for key in session.fields}, ensure_ascii=False, indent=2))
        elif args.action == 'config-import':
            try:
                raw = sys.stdin.read(LIMIT + 1)
                if len(raw) > LIMIT:
                    raise ValueError
                payload = json.loads(raw, object_pairs_hook=unique_fields)
            except (ValueError, TypeError, RecursionError):
                raise SetupError('Invalid configuration JSON') from None
            if not isinstance(payload, dict) or len(payload) > len(session.fields):
                raise SetupError('Expected an object of formal setting keys')
            for key, value in payload.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    raise SetupError('Configuration values must be strings')
                session.set(key, value)
            session.save(apply=args.apply)
            print('Configuration saved' if args.apply else 'Configuration validated; no change')
        elif args.action in ('config-backups', 'prompt-backups'):
            if args.action == 'config-backups' and not args.details:
                for record in session.backup_records('env', include_all=args.all):
                    print(record.name)
            else:
                kind = 'env' if args.action == 'config-backups' else 'prompt'
                for record in session.backup_records(kind, include_all=args.all):
                    print(json.dumps(_backup_metadata(record), ensure_ascii=False))
        elif args.action in ('config-backup-preview', 'prompt-backup-preview'):
            if not args.backup:
                raise SetupError('Specify a backup filename for preview')
            kind = 'env' if args.action == 'config-backup-preview' else 'prompt'
            _print_backup_preview(session.backup_preview(kind, args.backup), show_prompt_text=kind == 'prompt')
        elif args.action == 'config-restore':
            if not args.backup:
                raise SetupError('Specify --backup from config-backups')
            if not args.apply:
                _print_backup_preview(session.backup_preview('env', args.backup))
            result = session.restore_configuration(args.backup, apply=args.apply)
            if args.apply:
                print('Configuration restored; previous file backup:', result or '(unchanged)')
                print('Overwritten target: .env; previous version remains available for undo')
            else:
                print('Restore validated; no file changed')
        elif args.action == 'guild-list':
            # Local metadata only. Do not emit guild IDs or private role IDs in CLI logs.
            entries = session.guild_entries()
            print('Configured Discord servers:', len(entries))
            for row in entries:
                print(row['mode'], 'channels:', len(row['channel_ids']))
        elif args.action == 'guild-import':
            # Import a complete canonical registry via stdin; no IDs in command-line history.
            payload = sys.stdin.read(65537)
            if len(payload) > 65536:
                raise SetupError('Invalid Discord guild registry; no changes staged')
            session.set_guilds(payload.strip())
            session.save(apply=args.apply)
            print('Guild registry saved' if args.apply else 'Guild registry validated; no changes saved')
        elif args.action == 'provider-guide':
            if 'PROVIDER' in session.fields:
                print('Supported providers:', ', '.join(session.profile.provider_options))
                print('Use set --key PROVIDER / MODEL / BASE_URL; API_KEY is masked in TUI')
            else:
                print('This profile uses 1min.AI; use set --key ONEMIN_MODEL or TUI provider guide')
        elif args.action == 'prompt-generate':
            try:
                raw = sys.stdin.read(65537)
                if len(raw) > 65536:
                    raise ValueError
                props = json.loads(raw, object_pairs_hook=unique_fields)
            except (ValueError, TypeError, RecursionError):
                raise SetupError('Invalid guided Prompt JSON') from None
            fields = ('role', 'tasks', 'tone', 'rules', 'language')
            if not isinstance(props, dict) or set(props) - set(fields) or any(
                    not isinstance(v, str) for v in props.values()):
                raise SetupError('Unexpected guided Prompt fields')
            print(session.draft(**{key: props.get(key, '') for key in fields}), end='')
        elif args.action == 'prompt-preview':
            print(session.preview_prompt(session.read_prompt()))
        elif args.action == 'prompt-show':
            print(session.read_prompt(), end='')
        elif args.action == 'prompt-edit':
            text = sys.stdin.read(65537)
            session.save_prompt(text, apply=False)
            if args.apply:
                backup = session.save_prompt(text, apply=True)
                print('Current Prompt saved; backup:', backup or '(unchanged)')
            else:
                print('Current Prompt validated; no file changed; use --apply')
        elif args.action == 'prompt-restore':
            if not args.backup:
                raise SetupError('Specify --backup with a previously created backup filename')
            if not args.apply:
                _print_backup_preview(session.backup_preview('prompt', args.backup))
            result = session.restore_prompt(args.backup, apply=args.apply)
            if args.apply:
                print('Current Prompt restored; previous version backup:', result or '(unchanged)')
                print('Overwritten target:', session.selected_prompt())
                print('Only valid backups can undo a restore.')
            else:
                print('Restore validated; no file changed; use --apply')
        elif args.action == 'prompt-draft':
            # Accept the complete editable prompt via stdin, never shell arguments.
            text = sys.stdin.read(65537)
            if args.apply:
                if args.activate:
                    name = session.stage_prompt(text)
                    session.save(apply=True)
                    print('Role settings selected for next start:', name, '(service not restarted)')
                else:
                    print('Local role draft saved:', session.export_prompt(text), '(not selected)')
            else:
                _draft_bytes(text)
                print('Prompt draft valid; use --apply to save')
        elif args.action == 'init':
            if session.original is not None:
                raise SetupError('Existing profile; use edit instead')
            # A placeholder template is intentionally not runnable.
            save_env(session.path, session.staged(), original=None, apply=args.apply)
            print('Template written; configure required settings' if args.apply else 'Template preview; use --apply')
        else:
            if args.key not in session.fields:
                raise SetupError('Specify an editable --key')
            field = session.fields[args.key]
            if args.stdin_value:
                raw = sys.stdin.read(LIMIT + 1)
                if len(raw) > LIMIT:
                    raise SetupError('Unsupported setting value')
                value = raw.rstrip('\r\n')
            else:
                value = getpass.getpass('New value: ') if field.secret else input('New value: ')
            session.set(args.key, value)
            session.save(apply=args.apply)
            print('Saved' if args.apply else 'Validation passed; no change saved')
    except (EOFError, KeyboardInterrupt):
        print('Cancelled; no further changes saved', file=sys.stderr)
        return 130
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
