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


def _gui_backup_choice(parent, title, names, locale):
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


def _scroll_form(parent):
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
        # Combobox popups and Text widgets keep their own scrolling behavior.
        if isinstance(event.widget, (ttk.Combobox, tk.Text)):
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
        y = event.widget.winfo_rooty() - form.winfo_rooty()
        visible_top = canvas.canvasy(0)
        height = canvas.winfo_height()
        if y < visible_top or y + event.widget.winfo_height() > visible_top + height:
            canvas.yview_moveto(max(0, y - 30) / max(1, form.winfo_height()))
    return form, canvas, bind_children, reveal


def desktop_guilds(session, root, variable, status, locale=None):
    """Manage guild policies locally; commit to .env only via main Save."""
    import tkinter as tk
    from tkinter import ttk
    from .setup_i18n import text, error_message
    locale = locale or ('en' if session.value('UI_LOCALE') == 'en' else 'zh-TW')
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
    try:
        import tkinter as tk
        from tkinter import ttk
        root = tk.Tk()
    except (ImportError, RuntimeError):
        raise SetupError('Desktop UI unavailable; use setup-tui') from None
    except Exception:
        raise SetupError('Unable to open desktop UI; use setup-tui') from None
    locale = 'en' if session.value('UI_LOCALE') == 'en' else 'zh-TW'
    t = lambda key, **v: text(key, locale, **v)
    root.geometry('780x660')
    root.minsize(440, 360)
    bindings = []
    widgets = {}
    status = tk.StringVar()
    def label(parent, key, **options):
        widget = ttk.Label(parent, text=t(key), **options)
        bindings.append(lambda w=widget, k=key: w.configure(text=t(k)))
        return widget
    def button(parent, key, command):
        widget = ttk.Button(parent, text=t(key), command=command)
        bindings.append(lambda w=widget, k=key: w.configure(text=t(k)))
        return widget
    header = ttk.Frame(root, padding=(10, 8))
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
    footer = ttk.Frame(root, padding=8)
    footer.pack(side='bottom', fill='x')
    status_label = ttk.Label(footer, textvariable=status, wraplength=400, justify='left')
    status_label.pack(fill='x', pady=(0, 5))
    actions = ttk.Frame(footer)
    actions.pack(fill='x')
    book = ttk.Notebook(root)
    book.enable_traversal()
    book.pack(fill='both', expand=True, padx=10, pady=(0, 5))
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
        ttk.Label(form, text=field.key).pack(anchor='w', pady=(9, 2))
        var = tk.StringVar(value=session.value(field.key))
        if field.key == 'UI_LOCALE':
            widget = ttk.Combobox(form, textvariable=var, values=('zh-TW', 'en'), state='readonly')
            widget.bind('<<ComboboxSelected>>', lambda e, v=var: change_locale(v.get()))
        elif field.kind == 'boolean':
            widget = ttk.Combobox(form, textvariable=var, values=('true', 'false', ''), state='readonly')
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
        help_label = ttk.Label(form, text=field_help(field, locale), wraplength=360, justify='left')
        help_label.pack(fill='x')
        bindings.append(lambda w=help_label, f=field: w.configure(text=field_help(f, locale)))
        if field.key in ('PROVIDER', 'ONEMIN_MODEL'):
            label(form, 'provider_help' if field.key == 'PROVIDER' else 'qli_provider_help', wraplength=360, justify='left').pack(fill='x')
        widgets[field.key] = var
    prompt_page = ttk.Frame(book)
    book.add(prompt_page, text=t('prompt'))
    tabs.append((prompt_page, None))
    form, canvas, bind_scroll, reveal = _scroll_form(prompt_page)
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
        original = session.document.values()
        for key in tuple(session.changes):
            if session.changes[key] == original.get(key, ''):
                del session.changes[key]
    def prompt_dirty():
        return editor.get('1.0', 'end-1c') != (session._prompt_snapshot or '')
    def confirm(key, **values):
        return _gui_confirm(root, t('confirm'), t(key, **values), locale)
    def fail(exc):
        status.set(error_message(exc, locale))
    def set_editor(value):
        editor.delete('1.0', 'end')
        editor.insert('1.0', value)
    def draft():
        try:
            if prompt_dirty() and not confirm('replace_draft'):
                return
            set_editor(session.draft(**{k: v.get() for k, v in fields.items()}, locale=locale))
        except ValueError as exc:
            fail(exc)
    def load_prompt(ask=True):
        try:
            if ask and prompt_dirty() and not confirm('discard_prompt'):
                return
            collect()
            set_editor(session.read_prompt())
            status.set(t('loaded'))
        except SetupError as exc:
            fail(exc)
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
            private = session.root / '.env.private'
            directory = private / 'prompt-backups'
            names = () if private.is_symlink() or directory.is_symlink() else tuple(sorted(
                p.name for p in directory.glob('prompt-backup-*.txt') if p.is_file() and not p.is_symlink()))
            if not names:
                status.set(t('no_prompt_backups'))
                return
            filename = _gui_backup_choice(root, t('restore_prompt'), names, locale)
            if filename:
                session.restore_prompt(filename, apply=False)
                if confirm('restore_prompt_confirm'):
                    backup = session.restore_prompt(filename, apply=True)
                    set_editor(session._prompt_snapshot)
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
        button(tools, key, command).grid(row=index // 2, column=index % 2, sticky='ew', padx=2, pady=2)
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
    def change_locale(code):
        nonlocal locale
        locale = code
        if 'UI_LOCALE' in widgets:
            widgets['UI_LOCALE'].set(code)
            if code != session.value('UI_LOCALE'):
                session.set('UI_LOCALE', code)
        language.set(next(k for k, v in LANGUAGES.items() if v == code))
        translate()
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
            filename = _gui_backup_choice(root, t('restore_env'), names, locale)
            if filename:
                session.restore_configuration(filename, apply=False)
                if confirm('restore_env_confirm'):
                    backup = session.restore_configuration(filename, apply=True)
                    for key, var in widgets.items():
                        var.set(session.value(key))
                    restored_locale = 'en' if session.value('UI_LOCALE') == 'en' else 'zh-TW'
                    change_locale(restored_locale)
                    load_prompt(ask=False)
                    status.set(t('env_restored', backup=backup or t('unchanged')))
        except SetupError as exc:
            fail(exc)
    def close():
        dirty = (any(var.get() != session.document.values().get(key, '') for key, var in widgets.items())
                 or bool(session.preview()) or prompt_dirty())
        if not dirty or confirm('discard_close'):
            root.destroy()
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
