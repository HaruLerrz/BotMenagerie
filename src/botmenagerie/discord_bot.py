"""Discord transport only; never touches provider secrets or user content logs."""
import io
import logging
import asyncio

from .config import Config
from .providers import ProviderError, Reply, create_provider
from .runtime import AccessError, BusyError, QuotaError, RequestError, Runtime
from .assets import InputFile, MAX_ATTACHMENTS, MAX_FILE_BYTES
from .web_evidence import evidence_json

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


def search_attachment(reply: Reply) -> tuple[str, bytes] | None:
    """Metadata sidecar for JSON mode; never corrupt the user's requested JSON schema."""
    if reply.search_status is None:
        return None
    return ('search-sources.json', evidence_json(reply.sources, reply.search_status, reply.search_entries))


async def read_files(attachments) -> tuple[InputFile, ...]:
    """Only read Discord-attached bytes (not URLs chosen by an AI model)."""
    if len(attachments) > MAX_ATTACHMENTS:
        raise RequestError('At most two attachments are supported')
    files = []
    for attachment in attachments:
        if attachment.size > MAX_FILE_BYTES:
            raise RequestError('Attachment exceeds 8 MiB')
        try:
            data = await asyncio.wait_for(attachment.read(), timeout=30)
        except (asyncio.TimeoutError, OSError) as exc:
            raise RequestError('Unable to read attachment') from exc
        files.append(InputFile(attachment.filename, data))
    return tuple(files)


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
            if not question and not message.attachments:
                return
            try:
                files = await read_files(message.attachments)
                result = await runtime.ask(guild_id=message.guild.id, channel_id=message.channel.id,
                                           user_id=message.author.id, private=False,
                                           question=question or 'Please analyze the attached files.', files=files,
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
    @app_commands.describe(question="Your question", private="Only you can see this reply",
                           json_output="Return a validated JSON object as an attachment",
                           attachment="Optional image, document, spreadsheet or text file",
                           attachment2="Optional second attachment", web="Search mode: auto, on or off")
    @app_commands.choices(web=[app_commands.Choice(name="Automatic", value="auto"),
                               app_commands.Choice(name="Force search", value="on"),
                               app_commands.Choice(name="No search", value="off")])
    async def ask(i: discord.Interaction, question: app_commands.Range[str, 1, 6000],
                  private: bool = (not cfg.public_default), json_output: bool = False,
                  attachment: discord.Attachment | None = None,
                  attachment2: discord.Attachment | None = None, web: str = "auto"):
        if not await allowed(i):
            return
        await i.response.defer(ephemeral=private, thinking=True)
        try:
            files = await read_files([f for f in (attachment, attachment2) if f is not None])
            result = await runtime.ask(guild_id=i.guild_id, channel_id=i.channel_id,
                                       user_id=i.user.id, private=private, question=question,
                                       json_output=json_output, files=files, web=web,
                                       role_ids={r.id for r in getattr(i.user, "roles", [])})
            content, file = message_payload(result, json_output=json_output)
            opts = {"allowed_mentions": mention_policy}
            outputs = []
            if file:
                if len(file[1]) > 7 * 1024 * 1024:
                    content = "Reply too large to attach."
                else:
                    outputs.append(discord.File(io.BytesIO(file[1]), filename=file[0]))
            if json_output:
                sidecar = search_attachment(result)
                if sidecar:
                    outputs.append(discord.File(io.BytesIO(sidecar[1]), filename=sidecar[0]))
            if outputs:
                opts["attachments"] = outputs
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
            f"Text: yes; validated JSON: {'enabled' if cap.validated_json and cfg.json_enabled else 'disabled'}; "
            f"images: {'enabled' if cap.images and cfg.attachments_enabled and cfg.extra_enabled else 'disabled'}; "
            f"remote documents: {'enabled' if cap.documents and cfg.attachments_enabled and cfg.extra_enabled else 'disabled'}; "
            f"local text/XLSX: {'enabled' if cfg.attachments_enabled and cfg.extra_enabled else 'disabled'}; "
            f"web search: {'enabled' if cap.web_search and cfg.search_enabled and cfg.extra_enabled else 'disabled'}; "
            f"YouTube transcript attempt: {'enabled' if cap.youtube and cfg.youtube_enabled and cfg.extra_enabled else 'disabled'}.\n"
            "Models, endpoints and costs vary. Uploaded files may be sent to the provider. Do not submit secrets.", ephemeral=True, allowed_mentions=mention_policy)

    @group.command(name="help", description="Commands, options and privacy")
    async def help_command(i: discord.Interaction):
        if not await allowed(i):
            return
        await i.response.send_message(
            f"**{cfg.bot_name} usage**\n"
            "`/ask` supports a question, public/private reply, validated JSON, "
            "up to two attachments (8 MiB each), and web auto/on/off. "
            "A provider may not support every option.\n"
            "`/reset` clears local context; `/usage` shows attempt counts, not credits; "
            "`/about` shows enabled provider capabilities.\n"
            "Search and remote media may cost extra API credits. Avoid sensitive data. "
            "Local reset does not erase provider records.",
            ephemeral=True, allowed_mentions=mention_policy)

    bot.tree.add_command(group, guild=guild)
    return bot
