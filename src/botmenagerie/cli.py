"""Non-interactive CLI with no secrets in its status output."""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv

from .config import Config, SUPPORTED
from .discord_bot import build_client
from .env_organizer import organize_file, EnvFormatError
from .output import TextNormalizer
from .shutdown import run_client
from .guild_migration import migrate_file


def main():
    parser = argparse.ArgumentParser(
        description="BotMenagerie – configurable Discord AI bot",
        epilog=("organize-env is a repository-checkout workflow requiring regular .env and "
                ".env.example files in the current directory. For a wheel-installed profile, "
                "use init for first setup and python -m botmenagerie.setup_wizard tui (or gui) to edit settings; "
                "init does not create .env.example."),
    )
    parser.add_argument("action", choices=("run", "check", "providers", "organize-env", "migrate-guilds", "init"), nargs="?", default="run")
    parser.add_argument("--apply", action="store_true", help="Write changes for organize-env or migrate-guilds; default is read-only preview")
    opts = parser.parse_args()
    if opts.action == "init":
        from .bootstrap import init_profile
        try:
            created = init_profile(Path.cwd(), apply=opts.apply)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        if opts.apply:
            print("Local .env initialized; " +
                  ("default persona installed" if created else "existing persona preserved") +
                  "; fill credentials before botmenagerie check")
        else:
            print("Initialization preview; no file changed; use init --apply")
        return
    if opts.action == "migrate-guilds":
        try:
            changed, count, backup = migrate_file(Path.cwd()/".env", "mena", apply=opts.apply)
        except (ValueError, OSError):
            parser.error("Guild migration refused; verify .env syntax and route settings")
        print(f"GUILD MIGRATION {'PASS' if opts.apply or not changed else 'PREVIEW PASS'} ({count} guilds); " + (f"backup: {backup.name}" if backup else "no file changed"))
        return
    if opts.action == "organize-env":
        try:
            changed, backup = organize_file(Path.cwd(), apply=opts.apply)
        except (EnvFormatError, OSError) as exc:
            parser.error(str(exc) if isinstance(exc, EnvFormatError) else "Unable to safely read/write environment files")
        if backup is not None:
            print(f"ENV ORGANIZE PASS: all existing assignments preserved; backup: {backup.name}")
        elif changed:
            print("ENV ORGANIZE PREVIEW PASS: no file changed; pass --apply to format")
        else:
            print("ENV ORGANIZE PASS: already organized; no file changed")
        return
    if opts.apply:
        parser.error("--apply is only supported with organize-env or migrate-guilds")
    if opts.action == "providers":
        print("Available text provider adapters:")
        for name in SUPPORTED:
            print("  " + name)
        print("Image, document, search, tool and native structured-output support vary by adapter/model.")
        return
    # Match EnvDocument even when python-dotenv keeps a BOM in the first key.
    # Preserve process overrides and never rewrite the operator's file.
    load_dotenv(dotenv_path=Path.cwd() / ".env", encoding="utf-8-sig", override=False)
    try:
        cfg = Config.from_env(root=Path.cwd())
        TextNormalizer(cfg)
    except ValueError as exc:
        parser.error(str(exc))
    if opts.action == "check":
        print(f"Configuration OK: {cfg.public_description()}; guild/channel/owner present; credentials not displayed.")
        print("Startup check includes process variables, which override .env. No running service was queried.")
        return
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    client = build_client(cfg)
    run_client(client, cfg.discord_token)


if __name__ == "__main__":
    main()
