import ast
import pytest
from pathlib import Path
from botmenagerie.providers import Reply
from botmenagerie.discord_bot import message_payload, _utf16units


def test_message_payload_small():
    assert message_payload(Reply("Hello")) == ("Hello", None)


def test_message_payload_json():
    text, attached = message_payload(Reply('{"ok":true}'), json_output=True)
    assert attached == ("answer.json", b'{"ok":true}')


def test_message_payload_long_unicode():
    assert _utf16units("🐿️") > 1
    text, attached = message_payload(Reply("🐿️" * 1000))
    assert attached[0] == "answer.txt"


def test_discord_transport_parses_without_network():
    path = Path(__file__).parents[1] / "src" / "botmenagerie" / "discord_bot.py"
    source = path.read_text(encoding="utf-8")
    ast.parse(source)
    assert "AllowedMentions.none()" in source
    assert "message.author.bot" in source
    assert "message.webhook_id" in source


def test_dynamic_discord_annotations_are_evaluated_in_closure():
    # Discord and app_commands are imported inside build_client. Deferred string
    # annotations would lose those local names when discord.py resolves parameters.
    path = Path(__file__).parents[1] / "src" / "botmenagerie" / "discord_bot.py"
    source = path.read_text(encoding="utf-8")
    assert "from __future__ import annotations" not in source
    assert "from discord import app_commands" in source


@pytest.mark.asyncio
async def test_real_discord_command_registration(config):
    # Instantiate the actual discord.py client and slash command schema, without
    # a Discord token, Gateway connection, or provider API request.
    discord = pytest.importorskip("discord")
    from botmenagerie.discord_bot import build_client

    client = build_client(config)
    try:
        groups = client.tree.get_commands(guild=discord.Object(id=config.guild_id))
        assert len(groups) == 1
        group = groups[0]
        assert group.name == config.command_group
        assert {command.name for command in group.commands} == {"ask", "reset", "usage", "usage_stats", "about", "help"}
        stats = next(command for command in group.commands if command.name == "usage_stats")
        assert [param.name for param in stats.parameters] == ["days", "export", "detailed"]
        days, export, detailed = stats.parameters
        assert days.type == discord.AppCommandOptionType.integer and not days.choices and not days.required and days.default == 1
        assert export.type == detailed.type == discord.AppCommandOptionType.boolean
        assert not detailed.required and detailed.default is False
        ask = next(command for command in group.commands if command.name == "ask")
        assert [param.name for param in ask.parameters] == [
            "question", "private", "json_output", "attachment", "attachment2", "web", "read_links"
        ]
        links = next(param for param in ask.parameters if param.name == "read_links")
        assert links.type == discord.AppCommandOptionType.boolean
        assert not links.required and links.default is False
    finally:
        await client.close()
