"""Non-interactive CLI with no secrets in its status output."""
from __future__ import annotations

import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv

from .config import Config, SUPPORTED
from .discord_bot import build_client


def main():
    parser = argparse.ArgumentParser(description="BotMenagerie – configurable Discord AI bot")
    parser.add_argument("action", choices=("run", "check", "providers"), nargs="?", default="run")
    opts = parser.parse_args()
    if opts.action == "providers":
        print("Available text provider adapters:")
        for name in SUPPORTED:
            print("  " + name)
        print("Image, document, search, tool and native structured-output support vary by adapter/model.")
        return
    load_dotenv(dotenv_path=Path.cwd() / ".env", override=False)
    try:
        cfg = Config.from_env(root=Path.cwd())
    except ValueError as exc:
        parser.error(str(exc))
    if opts.action == "check":
        print(f"Configuration OK: {cfg.public_description()}; guild/channel/owner present; credentials not displayed.")
        return
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    client = build_client(cfg)
    client.run(cfg.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
