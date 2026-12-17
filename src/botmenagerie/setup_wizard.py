"""Local setup UI and headless CLI/TUI; profile adapters contain runtime rules."""
from __future__ import annotations

import argparse
import getpass
import json
import os
import tempfile
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .setup_model import EnvDocument, SetupError, field_specs, read_env, save_env, template_bytes
from .setup_persona import draft_persona, effective_prompt
from .setup_guilds import GuildEditError, read_registry, update_registry
from .setup_prompt import PromptEditError, read_current, write_current, restore_current


@dataclass(frozen=True)
class Profile:
    template: bytes
    validate: Callable[[dict[str, str], Path], None]
    secret_keys: frozenset[str]
    fixed_name: str | None = None
    prompt_default: str = "persona.txt"
    guild_validator: Callable[[str], object] | None = None
    provider_options: tuple[str, ...] = ()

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
                   guild_validator=parse_guilds, provider_options=tuple(SUPPORTED))


class Session:
    def __init__(self, root: Path, profile: Profile):
        self.root = root
        self.profile = profile
        self.path = root / '.env'
        current = read_env(self.path)
        self.original = current.original if current is not None else None
        self.document = current if current is not None else EnvDocument(profile.template)
        self.fields = {field.key: field for field in profile.fields()}
        self.changes = {}
        self._prompt_snapshot = None
        self._prompt_selection = None

    def value(self, key):
        return self.changes.get(key, self.document.values().get(key, ''))

    def set(self, key, value):
        if key not in self.fields:
            raise SetupError('Unknown setting')
        # Validate encoding immediately; preserve all other lines.
        self.document.stage({key: value}, allowed=set(self.fields))
        self.changes[key] = value

    def staged(self):
        return self.document.stage(self.changes, allowed=set(self.fields))

    def preview(self):
        return self.document.changed_keys(self.staged())

    def validate(self):
        try:
            self.profile.validate(EnvDocument(self.staged()).values(), self.root)
        except (ValueError, OSError, ImportError):
            raise SetupError('Configuration validation failed; check required fields and runtime dependencies') from None

    def save(self, *, apply=False):
        self.validate()
        result = self.staged()
        backup = save_env(self.path, result, original=self.original, apply=apply)
        if apply:
            self.original = result
            self.document = EnvDocument(result)
            self.changes.clear()
        return backup

    def configuration_backups(self):
        """Return local backup filenames only, never their contents."""
        try:
            return tuple(sorted(path.name for path in self.root.glob('.env.setup-backup-*')
                                if path.is_file() and not path.is_symlink()))
        except OSError:
            raise SetupError('Unable to inspect local configuration backups') from None

    def restore_configuration(self, backup_name, *, apply=False):
        if self.changes:
            raise SetupError('Save or discard staged edits before restoring')
        if (not isinstance(backup_name, str) or not backup_name.startswith('.env.setup-backup-')
                or '/' in backup_name or '\\' in backup_name or len(backup_name) > 160):
            raise SetupError('Invalid configuration backup filename')
        path = self.root / backup_name
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 1000000:
                raise SetupError('Configuration backup missing or oversized')
            previous = EnvDocument(path.read_bytes())
            self.profile.validate(previous.values(), self.root)
            result = save_env(self.path, previous.original, original=self.original, apply=apply)
        except (OSError, UnicodeError, ValueError):
            raise SetupError('Unable to validate or restore configuration backup') from None
        if apply:
            self.original = previous.original
            self.document = previous
            self.changes.clear()
        return result

    def name(self):
        return self.profile.fixed_name or self.value('BOT_NAME')

    def selected_prompt(self):
        # Profiles without PROMPT_FILE always use their existing runtime asset.
        # Q栗 therefore edits system_prompt.txt even if legacy .env has unknown keys.
        selected = self.value('PROMPT_FILE') if 'PROMPT_FILE' in self.fields else ''
        return selected or self.profile.prompt_default

    def read_prompt(self):
        selection = self.selected_prompt()
        try:
            value = read_current(self.root, selection)
        except PromptEditError as exc:
            raise SetupError(str(exc)) from None
        self._prompt_snapshot = value
        self._prompt_selection = selection
        return value

    def _writable_prompt(self):
        selected = self.selected_prompt()
        if 'PROMPT_FILE' in self.fields:
            active = self.document.values().get('PROMPT_FILE') or self.profile.prompt_default
            if selected != active:
                raise SetupError('Save .env Prompt selection and reload before writing it')
        return selected

    def save_prompt(self, text, *, apply=False):
        selection = self._writable_prompt()
        if self._prompt_selection is not None and self._prompt_selection != selection:
            raise SetupError('Prompt selection changed; reload it before saving')
        if self._prompt_snapshot is None:
            self.read_prompt()
        try:
            backup = write_current(self.root, selection, text,
                                   expected=self._prompt_snapshot, apply=apply)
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
        if self._prompt_snapshot is None:
            self.read_prompt()
        try:
            backup = restore_current(self.root, selection, backup_name,
                                     expected=self._prompt_snapshot, apply=apply)
        except PromptEditError as exc:
            raise SetupError(str(exc)) from None
        if apply:
            self.read_prompt()
        return backup

    def export_prompt(self, text):
        # A new file only; never replace a tracked or existing prompt. Both
        # repositories must ignore .env.* in Git and Docker.
        payload = text.encode("utf-8")
        if not text.strip() or b"\x00" in payload or len(payload) > 65536:
            raise SetupError("Invalid or oversized prompt")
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

    def guild_entries(self):
        if self.profile.guild_validator is None or 'GUILDS_JSON' not in self.fields:
            raise SetupError('This profile does not support structured Discord servers')
        # Explicitly require an earlier, equivalence-checked migration of legacy routes.
        # Otherwise a new registry may silently replace the live legacy access policy.
        legacy_keys = ('DISCORD_GUILD_ID', 'DISCORD_CHANNEL_ID', 'CLASS_GUILD_ID',
                       'CLASS_CHANNEL_ID', 'ADDITIONAL_GUILDS_JSON',
                       'GUILD_CHANNEL_POLICIES_JSON')
        if self.value('GUILDS_JSON').strip() in ('', '[]') and any(
                key in self.document.values() for key in legacy_keys):
            raise SetupError('Legacy guild settings present; migrate before editing')
        try:
            return read_registry(self.value('GUILDS_JSON') or '[]',
                                 self.profile.guild_validator)
        except GuildEditError as exc:
            raise SetupError(str(exc)) from None

    def set_guilds(self, text):
        self.guild_entries()
        try:
            entries = read_registry(text, self.profile.guild_validator)
        except GuildEditError as exc:
            raise SetupError(str(exc)) from None
        if not entries and any(key in self.document.values() for key in (
                'DISCORD_GUILD_ID', 'DISCORD_CHANNEL_ID', 'CLASS_GUILD_ID',
                'CLASS_CHANNEL_ID', 'ADDITIONAL_GUILDS_JSON',
                'GUILD_CHANNEL_POLICIES_JSON')):
            raise SetupError('Clearing the registry would re-enable legacy routes')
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

    def draft(self, **kwargs):
        return draft_persona(**kwargs)

    def preview_prompt(self, text):
        return effective_prompt(text.strip(), self.name())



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


def terminal(session):
    if not sys.stdin.isatty():
        raise SetupError('Interactive setup requires a terminal')
    keys = list(session.fields)
    while True:
        for i, key in enumerate(keys, 1):
            field = session.fields[key]
            value = session.value(key)
            state = ('[set]' if value else '[empty]') if field.secret else (
                '[configured]' if field.kind in ('guilds', 'json') and value else
                value or '[unset]')
            print(f'{i:2}  {key}: {state}')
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
                choices = session.configuration_backups()
                print('Available local .env backup names:')
                for filename in choices:
                    print(filename)
                if choices:
                    selected = input('Backup filename (blank = cancel): ').strip()
                    if selected:
                        session.restore_configuration(selected, apply=False)
                        if input('Restore configuration with a new backup of current .env? [y/N] ').strip().lower() == 'y':
                            result = session.restore_configuration(selected, apply=True)
                            print('Configuration restored; previous .env backed up:', result)
            elif action == 'g':
                terminal_guilds(session)
            elif action == 'r':
                terminal_provider(session)
            elif action == 'p':
                current = session.read_prompt()
                mode = input('Current Prompt: e = edit full text; g = guided draft; q = cancel: ').strip().lower()
                if mode == 'q':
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
                        session.save_prompt(final_text, apply=False)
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
                print(field.help)
                value = getpass.getpass('New value: ') if field.secret else input('New value: ')
                session.set(key, value)
        except SetupError as exc:
            print(str(exc))


def desktop_guilds(session, root, variable, status):
    """Manage guild policies locally; commit to .env only via the main Save action."""
    import tkinter as tk
    from tkinter import ttk, messagebox
    try:
        session.guild_entries()
        if variable.get() != session.value('GUILDS_JSON'):
            session.set_guilds(variable.get())
    except SetupError as exc:
        status.set(str(exc))
        return

    dialog = tk.Toplevel(root)
    dialog.title('Discord servers / 伺服器')
    dialog.transient(root)
    dialog.geometry('610x520')
    frame = ttk.Frame(dialog, padding=10)
    frame.pack(fill='both', expand=True)

    tree = ttk.Treeview(frame, columns=('guild_id', 'mode', 'channels', 'members'), show='headings', height=7)
    for col, heading in (('guild_id', 'Guild ID'), ('mode', 'Mode'), ('channels', 'Channels'), ('members', 'Members')):
        tree.heading(col, text=heading)
        tree.column(col, width=120)
    tree.pack(fill='x')
    entries = []

    form = ttk.Frame(frame)
    form.pack(fill='x', pady=(8, 0))
    values = {}
    for row_index, (key, hint) in enumerate((
            ('guild_id', 'Guild ID'),
            ('mode', 'Mode'),
            ('channel_ids', 'Channel IDs (comma-separated)'),
            ('allow_members', 'Allow members'),
            ('allowed_role_id', 'Allowed role ID (0 = unrestricted)'),
            ('channel_id', 'Hint channel ID (optional)'))):
        ttk.Label(form, text=hint).grid(row=row_index, column=0, sticky='w', pady=3)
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
        control.grid(row=row_index, column=1, sticky='ew', padx=(10, 0), pady=3)
    form.columnconfigure(1, weight=1)

    def refresh():
        nonlocal entries
        entries = session.guild_entries()
        tree.delete(*tree.get_children())
        for index, item in enumerate(entries):
            tree.insert('', 'end', iid=str(index), values=(
                str(item['guild_id']), item['mode'], len(item['channel_ids']),
                'yes' if item['allow_members'] else 'no'))
        status.set('Guild edits staged locally; use the main Save button')

    def select(_event=None):
        selected = tree.selection()
        if not selected:
            return
        item = entries[int(selected[0])]
        for key in values:
            content = item.get(key, '')
            if key == 'channel_ids':
                content = ','.join(map(str, content))
            elif key == 'allow_members':
                content = 'true' if content else 'false'
            values[key].set(str(content))

    tree.bind('<<TreeviewSelect>>', select)

    def mutate(action):
        try:
            gid = _server_number(values['guild_id'].get())
            if action == 'remove':
                if not messagebox.askyesno('Confirm', 'Stage removal of this Discord server?', parent=dialog):
                    return
                session.change_guild(action='remove', guild_id=gid)
            else:
                channels = values['channel_ids'].get().strip()
                ids = tuple(_server_number(value) for value in channels.split(',') if value.strip())
                session.change_guild(
                    action='upsert', guild_id=gid,
                    mode=values['mode'].get(), channel_ids=ids,
                    allow_members=values['allow_members'].get() == 'true',
                    allowed_role_id=_server_number(values['allowed_role_id'].get().strip() or '0'),
                    channel_id=_server_number(values['channel_id'].get(), optional=True))
            variable.set(session.value('GUILDS_JSON'))
            refresh()
        except SetupError as exc:
            status.set(str(exc))
            messagebox.showerror('Discord server settings', str(exc), parent=dialog)

    buttons = ttk.Frame(frame)
    buttons.pack(fill='x', pady=10)
    ttk.Button(buttons, text='Stage add / update', command=lambda: mutate('upsert')).pack(side='left')
    ttk.Button(buttons, text='Stage removal', command=lambda: mutate('remove')).pack(side='left')
    ttk.Button(buttons, text='Done (save later)', command=dialog.destroy).pack(side='right')
    refresh()


def desktop(session):
    try:
        import tkinter as tk
        from tkinter import ttk, messagebox
        root = tk.Tk()
    except (ImportError, RuntimeError):
        raise SetupError('Desktop UI unavailable; use setup-tui') from None
    except Exception:
        raise SetupError('Unable to open desktop UI; use setup-tui') from None
    root.title('Bot configuration / 班寵設定')
    root.geometry('780x620')
    root.minsize(420, 320)
    status = tk.StringVar(value='Local setup / 本機設定')
    book = ttk.Notebook(root)
    book.pack(fill='both', expand=True, padx=10, pady=10)
    sections = {}
    widgets = {}
    for field in session.fields.values():
        if field.section not in sections:
            page = ttk.Frame(book)
            book.add(page, text=field.section)
            canvas = tk.Canvas(page, highlightthickness=0)
            bar = ttk.Scrollbar(page, orient='vertical', command=canvas.yview)
            canvas.configure(yscrollcommand=bar.set)
            bar.pack(side='right', fill='y')
            canvas.pack(side='left', fill='both', expand=True)
            form = ttk.Frame(canvas, padding=8)
            window = canvas.create_window((0, 0), window=form, anchor='nw')
            form.bind('<Configure>', lambda e, c=canvas: c.configure(scrollregion=c.bbox('all')))
            canvas.bind('<Configure>', lambda e, c=canvas, w=window: c.itemconfigure(w, width=e.width))
            sections[field.section] = form
        form = sections[field.section]
        ttk.Label(form, text=field.key).pack(anchor='w', pady=(9, 2))
        var = tk.StringVar(value=session.value(field.key))
        if field.kind == 'boolean':
            widget = ttk.Combobox(form, textvariable=var, values=('true', 'false', ''), state='readonly')
        elif field.key == 'PROVIDER' and session.profile.provider_options:
            widget = ttk.Combobox(form, textvariable=var,
                                  values=session.profile.provider_options, state='readonly')
        elif field.kind == 'guilds' and session.profile.guild_validator:
            row = ttk.Frame(form)
            row.pack(fill='x')
            widget = ttk.Entry(row, textvariable=var, state='readonly')
            widget.pack(side='left', fill='x', expand=True)
            ttk.Button(row, text='Edit servers',
                       command=lambda v=var: desktop_guilds(session, root, v, status)).pack(side='left')
        else:
            widget = ttk.Entry(form, textvariable=var, show='*' if field.secret else '')
        if not (field.kind == 'guilds' and session.profile.guild_validator):
            widget.pack(fill='x')
        if field.key == 'PROVIDER':
            ttk.Label(form, text='Select provider; configure MODEL / API_KEY / BASE_URL below. Validate before saving.',
                      wraplength=360, justify='left').pack(anchor='w')
        if field.help:
            ttk.Label(form, text=field.help, wraplength=360, justify='left').pack(anchor='w')
        widgets[field.key] = var
    page = ttk.Frame(book, padding=10)
    book.add(page, text='角色設定 / Prompt')
    editor = tk.Text(page, wrap='word', height=10)
    editor.pack(fill='both', expand=True)
    fields = {}
    for key in ('role', 'tasks', 'tone', 'rules', 'language'):
        row = ttk.Frame(page)
        row.pack(fill='x')
        ttk.Label(row, text=key, width=10).pack(side='left')
        var = tk.StringVar()
        ttk.Entry(row, textvariable=var).pack(side='left', fill='x', expand=True)
        fields[key] = var
    def draft():
        if editor.get('1.0', 'end-1c') != (session._prompt_snapshot or '') and not messagebox.askyesno('Prompt', 'Replace unsaved edits?'):
            return
        editor.delete('1.0', 'end')
        editor.insert('1.0', session.draft(**{k: v.get() for k, v in fields.items()}))
    tools = ttk.Frame(page)
    tools.pack(fill='x')
    ttk.Button(tools, text='Generate draft', command=draft).pack(side='left')
    def load_prompt():
        try:
            if (editor.get('1.0', 'end-1c') != (session._prompt_snapshot or '')
                    and not messagebox.askyesno('Prompt', 'Discard unsaved Prompt edits?')):
                return
            collect()
            text = session.read_prompt()
            editor.delete('1.0', 'end')
            editor.insert('1.0', text)
            status.set('Loaded current Prompt; no file changed')
        except SetupError as exc:
            status.set(str(exc))
    def save_current_prompt():
        try:
            collect()
            value = editor.get('1.0', 'end-1c')
            session.save_prompt(value, apply=False)
            if messagebox.askyesno('Prompt', 'Create backup and replace the current Prompt file? Restart is separate.'):
                backup = session.save_prompt(value, apply=True)
                status.set('Current Prompt saved; backup: ' + str(backup or '(unchanged)'))
        except SetupError as exc:
            status.set(str(exc))
    def export_prompt():
        try:
            path = session.export_prompt(editor.get('1.0', 'end-1c'))
            status.set('Local draft exported (not activated): ' + str(path))
        except SetupError as exc:
            status.set(str(exc))
    ttk.Button(tools, text='Reload current', command=load_prompt).pack(side='left')
    ttk.Button(tools, text='Save current + backup', command=save_current_prompt).pack(side='left')
    ttk.Button(tools, text='Export draft', command=export_prompt).pack(side='left')
    def collect():
        for key, var in widgets.items():
            if var.get() != session.value(key):
                session.set(key, var.get())
    def perform(save=False):
        try:
            collect()
            session.validate()
            if save and messagebox.askyesno('Save', 'Save .env?\n' + ', '.join(session.preview())):
                session.save(apply=True)
                status.set('Saved / 已儲存')
            else:
                status.set('Valid / 驗證通過')
        except SetupError as exc:
            status.set(str(exc))
    def restore_configuration_gui():
        try:
            from tkinter import simpledialog
            names = session.configuration_backups()
            if not names:
                status.set('No local configuration backups found')
                return
            if (any(var.get() != session.value(key) for key, var in widgets.items())
                    or session.changes
                    or editor.get('1.0', 'end-1c') != (session._prompt_snapshot or '')):
                raise SetupError('Save or discard unsaved edits before restoring')
            filename = simpledialog.askstring(
                'Restore .env', 'Available backup filenames:\n' + '\n'.join(names[-8:]) +
                '\nEnter the exact filename:', parent=root, initialvalue=names[-1])
            if not filename:
                return
            session.restore_configuration(filename, apply=False)
            if messagebox.askyesno('Restore .env', 'Restore this configuration? Current .env will be backed up.'):
                result = session.restore_configuration(filename, apply=True)
                for key, var in widgets.items():
                    var.set(session.value(key))
                load_prompt()
                status.set('Configuration restored; prior .env backup: ' + str(result))
        except SetupError as exc:
            status.set(str(exc))
    def close():
        dirty = (any(var.get() != session.document.values().get(key, '') for key, var in widgets.items())
                 or editor.get('1.0', 'end-1c') != (session._prompt_snapshot or ''))
        if not dirty or messagebox.askyesno('Close', 'Discard unsaved configuration or Prompt edits?'):
            root.destroy()
    footer = ttk.Frame(root, padding=8)
    footer.pack(fill='x')
    ttk.Label(footer, textvariable=status).pack(side='left', fill='x', expand=True)
    ttk.Button(footer, text='Validate', command=perform).pack(side='right')
    ttk.Button(footer, text='Save', command=lambda: perform(True)).pack(side='right')
    ttk.Button(footer, text='Restore .env', command=restore_configuration_gui).pack(side='right')
    root.protocol('WM_DELETE_WINDOW', close)
    load_prompt()
    root.mainloop()


def main(argv=None, *, profile=None):
    parser = argparse.ArgumentParser(description='Local configuration editor')
    parser.add_argument('action', choices=('gui', 'tui', 'list', 'check', 'set', 'init', 'config-export', 'config-import', 'config-backups', 'config-restore', 'prompt-generate', 'prompt-draft', 'prompt-show', 'prompt-edit', 'prompt-restore', 'guild-list', 'guild-import', 'provider-guide'))
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--key')
    parser.add_argument('--backup', help='Backup filename under local .env.private/prompt-backups')
    parser.add_argument('--apply', action='store_true')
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
                print(key, '[set]' if session.value(key) else '[unset]')
        elif args.action == 'check':
            session.validate()
            print('Configuration valid')
        elif args.action == 'config-export':
            values = session.document.values()
            print(json.dumps({key: ('[set]' if session.fields[key].secret and values.get(key)
                                    else '' if session.fields[key].secret else values.get(key, ''))
                              for key in session.fields}, ensure_ascii=False, indent=2))
        elif args.action == 'config-import':
            try:
                payload = json.loads(sys.stdin.read(1000001))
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
        elif args.action == 'config-backups':
            for filename in session.configuration_backups():
                print(filename)
        elif args.action == 'config-restore':
            if not args.backup:
                raise SetupError('Specify --backup from config-backups')
            result = session.restore_configuration(args.backup, apply=args.apply)
            if args.apply:
                print('Configuration restored; previous file backup:', result or '(unchanged)')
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
                props = json.loads(sys.stdin.read(65537))
            except (ValueError, TypeError, RecursionError):
                raise SetupError('Invalid guided Prompt JSON') from None
            fields = ('role', 'tasks', 'tone', 'rules', 'language')
            if not isinstance(props, dict) or set(props) - set(fields) or any(
                    not isinstance(v, str) for v in props.values()):
                raise SetupError('Unexpected guided Prompt fields')
            print(session.draft(**{key: props.get(key, '') for key in fields}))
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
            result = session.restore_prompt(args.backup, apply=args.apply)
            if args.apply:
                print('Current Prompt restored; previous version backup:', result or '(unchanged)')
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
                if not text.strip() or len(text.encode('utf-8')) > 65536 or '\x00' in text:
                    raise SetupError('Invalid or oversized prompt')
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
                value = sys.stdin.read(1000001).rstrip('\r\n')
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
