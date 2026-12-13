"""Discord transport only; never touches provider secrets or user content logs."""
import io
import logging

from .config import Config
from .providers import ProviderError, Reply, create_provider
from .runtime import AccessError, BusyError, QuotaError, RequestError, Runtime

log = logging.getLogger("botmenagerie")


def _utf16units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def message_payload(reply: Reply, json_output: bool = False) -> tuple[str, tuple[str, bytes] | None]:
    """Keep replies in one message or attach lossless UTF-8 content (Discord 2000-unit limit)."""
    if json_output:
        return "Valid JSON object attached.", ("answer.json", reply.text.encode("utf-8"))
    if _utf16units(reply.text) <= 1800:
        return reply.text, None
    return "Full reply attached.", ("answer.txt", reply.text.encode("utf-8"))


def build_client(cfg: Config, runtime: Runtime | None = None):
    try:
        import discord
        from discord import app_commands
    except ImportError as exc:
        raise RuntimeError("Install the project dependencies before starting the bot") from exc

    runtime = runtime or Runtime(cfg, create_provider(cfg))
    mention_policy = discord.AllowedMentions.none()

    class Client(discord.Client):
        def __init__(self):
            intents = discord.Intents.none()
            intents.guilds = True
            intents.guild_messages = True
            intents.message_content = cfg.message_content_intent
            super().__init__(intents=intents, allowed_mentions=mention_policy)
            self.tree = app_commands.CommandTree(self)

        async def setup_hook(self):
            await self.tree.sync(guild=discord.Object(id=cfg.guild_id))

        async def close(self):
            await runtime.close()
            await super().close()

        async def on_ready(self):
            log.info("Bot connected: provider=%s, guild configured=%s", cfg.provider, bool(cfg.guild_id))

        async def on_message(self, message):
            if message.guild is None or message.author.bot or message.webhook_id or message.is_system() or self.user is None:
                return
            if not any(m.id == self.user.id for m in message.mentions):
                return
            if not runtime.authorized(message.guild.id, message.channel.id, message.author.id,
                                      {r.id for r in getattr(message.author, "roles", [])}):
                return
            # Discord permits message content access for direct mentions; older clients may need portal intents.
            question = message.content.replace(f"<@{self.user.id}>", "").replace(f"<@!{self.user.id}>", "").strip()
            if not question:
                return
            try:
                result = await runtime.ask(guild_id=message.guild.id, channel_id=message.channel.id,
                                           user_id=message.author.id, private=False, question=question,
                                           role_ids={r.id for r in getattr(message.author, "roles", [])})
                content, file = message_payload(result)
                opts = {"mention_author": False, "allowed_mentions": mention_policy}
                if file:
                    if len(file[1]) > 7 * 1024 * 1024:
                        content, file = "Reply too large to attach.", None
                    else:
                        opts["file"] = discord.File(io.BytesIO(file[1]), filename=file[0])
                await message.reply(content, **opts)
            except (BusyError, QuotaError, RequestError, AccessError) as exc:
                await message.reply(str(exc), mention_author=False, allowed_mentions=mention_policy)
            except ProviderError:
                log.warning("Provider request failed; content redacted")
                await message.reply("AI provider could not answer. Check settings or try later.", mention_author=False, allowed_mentions=mention_policy)
            except Exception as exc:
                log.warning("Discord message handling failed type=%s", type(exc).__name__)
                await message.reply("Service error.", mention_author=False, allowed_mentions=mention_policy)

    bot = Client()
    guild = discord.Object(id=cfg.guild_id)
    group = app_commands.Group(name=cfg.command_group, description=f"{cfg.bot_name} AI commands")

    async def allowed(i) -> bool:
        roles = {r.id for r in getattr(i.user, "roles", [])}
        if runtime.authorized(i.guild_id, i.channel_id, i.user.id, roles):
            return True
        await i.response.send_message("Not available in this channel or to this member.", ephemeral=True)
        return False

    @group.command(name="ask", description="Ask the configured AI provider")
    @app_commands.describe(question="Your question", private="Only you can see this reply", json_output="Return a validated JSON object as an attachment")
    async def ask(i: discord.Interaction, question: app_commands.Range[str, 1, 6000], private: bool = (not cfg.public_default), json_output: bool = False):
        if not await allowed(i):
            return
        await i.response.defer(ephemeral=private, thinking=True)
        try:
            result = await runtime.ask(guild_id=i.guild_id, channel_id=i.channel_id, user_id=i.user.id,
                                       private=private, question=question, json_output=json_output,
                                       role_ids={r.id for r in getattr(i.user, "roles", [])})
            content, file = message_payload(result, json_output=json_output)
            opts = {"allowed_mentions": mention_policy}
            if file:
                if len(file[1]) > 7 * 1024 * 1024:
                    content, file = "Reply too large to attach.", None
                else:
                    opts["attachments"] = [discord.File(io.BytesIO(file[1]), filename=file[0])]
            await i.edit_original_response(content=content, **opts)
        except (BusyError, QuotaError, RequestError, AccessError) as exc:
            await i.edit_original_response(content=str(exc), allowed_mentions=mention_policy)
        except ProviderError:
            log.warning("Provider request failed; content redacted")
            await i.edit_original_response(content="AI provider could not answer. Check settings or try later.", allowed_mentions=mention_policy)
        except Exception as exc:
            log.warning("Slash request failed type=%s", type(exc).__name__)
            await i.edit_original_response(content="Service error.", allowed_mentions=mention_policy)

    @group.command(name="reset", description="Delete your local context in this channel")
    async def reset(i: discord.Interaction):
        if not await allowed(i):
            return
        runtime.history.reset(i.guild_id, i.channel_id, i.user.id)
        await i.response.send_message("Local conversation context cleared. Provider-side retention is separate.", ephemeral=True)

    @group.command(name="usage", description="Your daily generation-request count, not provider credits")
    async def usage(i: discord.Interaction):
        if not await allowed(i):
            return
        own, total = runtime.quota.counts(i.user.id)
        await i.response.send_message(f"Your attempted requests today: {own}; whole bot: {total}. This is not the API bill.", ephemeral=True)

    @group.command(name="about", description="Bot and provider capabilities")
    async def about(i: discord.Interaction):
        if not await allowed(i):
            return
        cap = runtime.provider.capabilities
        await i.response.send_message(
            f"**{cfg.bot_name}** · provider: `{cfg.provider}` · model: `{cfg.model}`\n"
            f"Text: yes; validated JSON: {'yes' if cap.validated_json else 'no'}; "
            f"images: {'yes' if cap.images else 'not yet'}; files: {'yes' if cap.documents else 'not yet'}; "
            f"web search: {'yes' if cap.web_search else 'not yet'}.\n"
            "Model/provider capabilities and fees vary. Do not submit secrets.", ephemeral=True, allowed_mentions=mention_policy)

    bot.tree.add_command(group, guild=guild)
    return bot
