"""Prevent account-specific identifiers and local secrets in distribution files."""
from pathlib import Path
import re


def test_no_embedded_discord_snowflakes_or_untracked_env():
    root = Path(__file__).parents[1]
    assert not (root / ".env").exists()
    for p in root.rglob("*"):
        if not p.is_file() or "__pycache__" in p.parts or ".pytest_cache" in p.parts:
            continue
        if p.suffix not in (".py", ".md", ".toml", ".txt", ".example", ".yaml", ".yml") and p.name not in ("Dockerfile", "compose.yaml", ".gitignore", ".dockerignore"):
            continue
        data = p.read_text(encoding="utf-8")
        assert not re.search(r"\b\d{17,21}\b", data), p
        assert not re.search(r"(?im)^\s*(?:discord_token|api_key)\s*=\s*(?!$|replace_)[\w-]{24,}", data), p
