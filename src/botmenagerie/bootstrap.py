"""First-run files for a wheel install, without Discord/API side effects."""
from __future__ import annotations

import os
from importlib.resources import files
from pathlib import Path

from .setup_model import SetupError, save_env, template_bytes


def init_profile(root: Path, *, apply: bool = False) -> bool:
    """Create a local .env and persona.txt, without overwriting existing files.

    Returns True if the persona was newly installed, False if already present.
    When apply is false, performs checks only and has no filesystem effects.
    """
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise SetupError('Expected a regular setup directory')
    env = root / '.env'
    persona = root / 'persona.txt'
    if env.is_symlink() or env.exists():
        raise SetupError('Existing .env; refuse to overwrite')
    if persona.is_symlink() or (persona.exists() and not persona.is_file()):
        raise SetupError('Existing persona is not a regular file')
    payload = files('botmenagerie').joinpath('persona.txt').read_bytes()
    if not payload.strip() or len(payload) > 65536:
        raise SetupError('Invalid bundled default persona')
    if persona.is_file():
        try:
            existing = persona.read_bytes()
            if not existing or len(existing) > 65536 or not existing.decode('utf-8').strip():
                raise SetupError('Existing persona is invalid')
        except (OSError, UnicodeError):
            raise SetupError('Unable to read existing persona') from None
    create_persona = not persona.exists()
    if not apply:
        return create_persona
    created = False
    try:
        if create_persona:
            fd = os.open(persona, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            created = True
            with os.fdopen(fd, 'wb') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        save_env(env, template_bytes(), original=None, apply=True)
        return created
    except BaseException:
        if created:
            persona.unlink(missing_ok=True)
        raise
