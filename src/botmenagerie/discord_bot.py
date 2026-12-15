"""Discord transport; routing and identity come from operator configuration."""
import asyncio
import io
import logging
import re
import time

from .config import Config
from .usage_meter import format_report
from .providers import ProviderError, Reply, create_provider
from .runtime import AccessError, BusyError, QuotaError, RequestError, Runtime
from .assets import InputFile, MAX_ATTACHMENTS, MAX_FILE_BYTES
from .routing import (ChannelScope, HintCooldown, hint_destination, resolve_channel_scope,
                      strip_bot_mentions, resolve_reply_message, quote_payload, managed_bot_role_mentions)
from .web_evidence import evidence_json
from .output import discord_tables, split_discord

log = logging.getLogger("botmenagerie")


def _utf16units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def display_name(name: str) -> str:
    # Treat operator-provided names as literal text, not Discord markdown or mentions.
    return re.sub(r"([\\`*_~|>\[\]#])", r"\\\1", name).replace("@", "@\u200b").replace("<", "<\u200b")


def message_payload(reply: Reply, json_output: bool = False) -> tuple[str, tuple[str, bytes] | None]:
    """Legacy single-message helper; JSON stays intact."""
    if json_output:
        return "Valid JSON object attached.", ("answer.json", reply.text.encode("utf-8"))
    if _utf16units(reply.text) <= 1800:
        return reply.text, None
    return "Full reply attached.", ("answer.txt", reply.text.encode("utf-8"))


def search_attachment(reply: Reply) -> tuple[str, bytes] | None:
    if reply.search_status is None:
        return None
    return ('search-sources.json', evidence_json(reply.sources, reply.search_status, reply.search_entries))


def _split_text(text: str, limit: int, max_parts: int) -> list[str] | None:
    return split_discord(text, limit, max_parts)


def render_reply(cfg: Config, reply: Reply, *, json_output: bool = False) -> tuple[list[str], list[tuple[str, bytes]]]:
    name = display_name(cfg.bot_name)
    # Provider model strings are operator supplied; truncate only header, never reply body.
    model = display_name(cfg.model[:64])
    header = f'**{name} · {model}**'
    if reply.truncated:
        header += '\n(Output limit reached; ask to continue.)'
    # Header length (including astral characters/escaping) is measured in UTF-16.
    limit = min(cfg.reply_chunk_units, 2000 - _utf16units(header) - 24)
    if json_output:
        if reply.truncated:
            raise ProviderError('Incomplete JSON response')
        content, file = 'Valid JSON object attached.', ('answer.json', reply.text.encode('utf-8'))
        files = [file]
        sidecar = search_attachment(reply)
        if sidecar:
            files.append(sidecar)
    else:
        display = discord_tables(reply.text, locale=cfg.output_locale) if cfg.discord_table_format else reply.text
        chunks = _split_text(display, limit, cfg.reply_max_parts) if limit > 0 else None
        if chunks:
            return ([f'{header}\n{chunk}' if len(chunks) == 1 else
                     f'{header} · {n}/{len(chunks)}\n{chunk}' for n, chunk in enumerate(chunks, 1)], [])
        content, files = 'Full reply attached.', [('answer.txt', reply.text.encode('utf-8'))]
    if any(len(data) > cfg.reply_file_max_bytes for _, data in files):
        raise RequestError('Reply exceeds the configured attachment limit; ask for a smaller output.')
    return [header + '\n' + content], files


async def read_files(attachments, cfg: Config | None = None) -> tuple[InputFile, ...]:
    """Read only explicitly supplied Discord attachments; enforce both declared and actual size."""
    max_count = cfg.attachment_max_count if cfg else MAX_ATTACHMENTS
    max_bytes = cfg.attachment_max_bytes if cfg else MAX_FILE_BYTES
    timeout = cfg.attachment_read_timeout_seconds if cfg else 30
    if len(attachments) > max_count:
        raise RequestError(f'At most {max_count} attachments are supported')
    if any(attachment.size > max_bytes for attachment in attachments):
        raise RequestError('Attachment exceeds 8 MiB' if max_bytes == MAX_FILE_BYTES else 'Attachment exceeds configured byte limit')
    files = []
    for attachment in attachments:
        try:
            data = await asyncio.wait_for(attachment.read(), timeout=timeout)
        except (asyncio.TimeoutError, OSError) as exc:
            raise RequestError('Unable to read attachment') from exc
        if not isinstance(data, bytes) or len(data) > max_bytes:
            raise RequestError('Attachment exceeds configured byte limit or is invalid')
        files.append(InputFile(attachment.filename, data))
    return tuple(files)


def _role_ids(user):
    return {r.id for r in getattr(user, 'roles', [])}


def visible_hint(cfg: Config, guild, channel_id, user) -> str | None:
    """Don't disclose a target channel the actor cannot actually view/use in Discord."""
    if guild is None or getattr(user, 'bot', False):
        return None
    destination = hint_destination(cfg, guild.id, channel_id, user.id, _role_ids(user))
    if destination is None:
        return None
    target = guild.get_channel(destination)
    if target is None:
        return None
    try:
        perms = target.permissions_for(user)
    except (AttributeError, TypeError):
        return None
    if not perms.view_channel or not perms.send_messages:
        return None
    return cfg.wrong_channel_hint_template.format(bot_name=display_name(cfg.bot_name), channel=f'<#{destination}>')


async def reply_to_this_bot(message, bot_id: int, *, message_type, http_exception) -> bool:
    """Follow only a same-channel explicit reply reference; never read another channel."""
    target = await resolve_reply_message(message, message_type=message_type)
    return target is not None and target.author.id == bot_id


def build_client(cfg: Config, runtime: Runtime | None = None):
    try:
        import discord
        from discord import app_commands
    except ImportError as exc:
        raise RuntimeError("Install the project dependencies before starting the bot") from exc

    runtime = runtime or Runtime(cfg, create_provider(cfg))
    mention_policy = discord.AllowedMentions.none()
    hint_cd = HintCooldown(cfg.wrong_channel_hint_cooldown_seconds, cfg.wrong_channel_hint_cache_capacity)
    guilds = [discord.Object(id=route.guild_id) for route in cfg.guild_routes if route.guild_id]
    name = display_name(cfg.bot_name)

    def channel_scope(channel, guild_id, channel_id, actor):
        return resolve_channel_scope(channel, guild_id, channel_id, actor,
                                     thread_type=getattr(discord, 'Thread', ()))

    def still_allowed(channel, guild_id, channel_id, actor, scope):
        if scope.parent_channel_id is None:
            return True
        # Recheck cached thread state before each delivery; Discord remains authoritative.
        return (channel_scope(channel, guild_id, channel_id, actor) == scope
                and runtime.authorized(guild_id, channel_id, actor.id, _role_ids(actor), scope=scope))

    def progress_writer(edit, *, json_output=False, can_deliver=lambda: True):
        last = None
        async def update(text):
            nonlocal last
            now = time.monotonic()
            if json_output or not can_deliver() or (last is not None and now - last < cfg.progress_update_seconds):
                return
            last = now
            # Plain status plus a bounded preview; never emit JSON fragments.
            preview = text[:cfg.progress_preview_chars]
            label = f'**{name} is answering…**' + ('\n' + preview if preview else '')
            try:
                await edit(content=label, allowed_mentions=mention_policy)
            except discord.HTTPException:
                pass
        return update

    def file_objects(files):
        return [discord.File(io.BytesIO(data), filename=filename) for filename, data in files]

    def provider_error_text(exc):
        # Do not reveal provider bodies, URLs, credentials, or arbitrary exceptions.
        if str(exc) == 'Response reached the output token limit; JSON is incomplete':
            return 'No complete JSON object was returned. Ask for a smaller output.'
        return f'{name} could not get a response from the AI provider. Check settings or try later; no automatic retry.'

    class Client(discord.Client):
        def __init__(self):
            intents = discord.Intents.none()
            intents.guilds = True
            intents.guild_messages = True
            intents.message_content = cfg.message_content_intent
            super().__init__(intents=intents, allowed_mentions=mention_policy)
            self.tree = app_commands.CommandTree(self)

        async def setup_hook(self):
            if cfg.onemin_model_check_enabled and cfg.provider == "onemin":
                await runtime.provider.check_model()
            for n, guild in enumerate(guilds):
                try:
                    await self.tree.sync(guild=guild)
                except discord.HTTPException as exc:
                    if n == 0:
                        raise
                    log.warning('Additional guild command sync failed; status=%s', exc.status)

        async def close(self):
            await runtime.close()
            await super().close()

        async def on_ready(self):
            log.info('Bot connected: provider=%s, configured guild count=%d', cfg.provider, len(guilds))

        async def on_message(self, message):
            if message.guild is None or message.author.bot or message.webhook_id is not None or message.is_system() or self.user is None:
                return
            gid, cid, uid = message.guild.id, message.channel.id, message.author.id
            roles = _role_ids(message.author)
            role_mentions = managed_bot_role_mentions(message, self.user.id, content_enabled=cfg.message_content_intent)
            mentioned = bool(role_mentions) or any(m.id == self.user.id for m in message.mentions)
            scope = channel_scope(message.channel, gid, cid, message.author)
            if scope is None:
                return  # Never send public guidance into an unusable thread.
            if not runtime.authorized(gid, cid, uid, roles, scope=scope):
                if mentioned:
                    hint = visible_hint(cfg, message.guild, cid, message.author)
                    if hint and hint_cd.allow(gid, cid, uid):
                        try:
                            await message.reply(hint, mention_author=False, allowed_mentions=mention_policy)
                        except discord.HTTPException:
                            log.debug('Wrong-channel hint could not be delivered')
                return
            can_deliver = lambda: still_allowed(message.channel, gid, cid, message.author, scope)
            target = None
            if message.reference and ((mentioned and cfg.reply_context_enabled) or
                    (not mentioned and cfg.reply_to_bot_enabled and cfg.message_content_intent
                     and (message.content or message.attachments))):
                target = await resolve_reply_message(message, message_type=discord.Message)
            replying = target is not None and target.author.id == self.user.id
            if not (mentioned or replying):
                return
            quoted_context = None
            if message.reference and cfg.reply_context_enabled:
                quoted_context = quote_payload(message, target)
                if quoted_context is None and not replying:
                    if can_deliver():
                        try:
                            await message.reply('I cannot read the referenced message text. Please paste the text and ask again.',
                                                mention_author=False, allowed_mentions=mention_policy)
                        except discord.HTTPException:
                            pass
                    return
            question = strip_bot_mentions(message.content or '', self.user.id, role_mentions)
            question = question or ('Please analyze the attached files.' if message.attachments else
                                    'Please explain the referenced message.' if quoted_context is not None else 'Hello!')
            original = None
            try:
                if message.attachments and not (cfg.extra_enabled and cfg.attachments_enabled):
                    raise RequestError('Attachments are disabled by the administrator')
                if len(question) > cfg.question_max_chars:
                    raise RequestError(f'Question must be 1..{cfg.question_max_chars} characters')
                if not can_deliver():
                    return
                original = await message.reply(f'**{name} is thinking…**', mention_author=False, allowed_mentions=mention_policy)
                if not can_deliver():
                    return
                result = await runtime.ask(guild_id=gid, channel_id=cid, user_id=uid,
                    private=False, question=question, role_ids=roles, scope=scope, quoted_context=quoted_context,
                    load_files=(lambda: read_files(message.attachments, cfg)) if message.attachments else None,
                    progress=progress_writer(original.edit, can_deliver=can_deliver))
                if not can_deliver():
                    return
                contents, attachments = render_reply(cfg, result)
                opts = {'allowed_mentions': mention_policy}
                if attachments:
                    opts['attachments'] = file_objects(attachments)
                await original.edit(content=contents[0], **opts)
                for content in contents[1:]:
                    if not can_deliver():
                        return
                    await message.channel.send(content, allowed_mentions=mention_policy)
                return
            except (BusyError, QuotaError, RequestError, AccessError) as exc:
                error = str(exc)
            except ProviderError as exc:
                log.warning('Provider request failed; content redacted')
                error = provider_error_text(exc)
            except Exception as exc:
                log.warning('Discord message handling failed type=%s', type(exc).__name__)
                error = 'Service error.'
            try:
                if not can_deliver():
                    return
                if original is not None:
                    await original.edit(content=error, allowed_mentions=mention_policy)
                else:
                    await message.reply(error, mention_author=False, allowed_mentions=mention_policy)
            except discord.HTTPException:
                log.warning('Discord error reply could not be delivered')

    bot = Client()
    group = app_commands.Group(name=cfg.command_group, description=f'{cfg.bot_name} AI commands')

    async def allowed(i) -> ChannelScope | None:
        scope = channel_scope(getattr(i, 'channel', None), i.guild_id, i.channel_id, i.user)
        if scope is not None and runtime.authorized(i.guild_id, i.channel_id, i.user.id, _role_ids(i.user), scope=scope):
            return scope
        hint = visible_hint(cfg, i.guild, i.channel_id, i.user) if scope is not None else None
        # Slash replies are private; don't share the public hint cooldown.
        await i.response.send_message(hint or 'Not available in this channel or to this member.',
                                      ephemeral=True, allowed_mentions=mention_policy)
        return None

    @group.command(name='ask', description='Ask the configured AI provider')
    @app_commands.describe(question='Your question', private='Only you can see this reply',
                           json_output='Return a validated JSON object as an attachment',
                           attachment='Optional image, document, spreadsheet or text file',
                           attachment2='Optional second attachment', web='Search mode: auto, on or off')
    @app_commands.choices(web=[app_commands.Choice(name='Automatic', value='auto'),
                               app_commands.Choice(name='Force search', value='on'),
                               app_commands.Choice(name='No search', value='off')])
    async def ask(i: discord.Interaction, question: app_commands.Range[str, 1, cfg.question_max_chars],
                  private: bool = (not cfg.public_default), json_output: bool = False,
                  attachment: discord.Attachment | None = None,
                  attachment2: discord.Attachment | None = None, web: str = 'auto'):
        scope = await allowed(i)
        if scope is None:
            return
        can_deliver = lambda: still_allowed(getattr(i, 'channel', None), i.guild_id, i.channel_id, i.user, scope)
        await i.response.defer(ephemeral=private, thinking=True)
        try:
            if not can_deliver():
                return
            supplied = [f for f in (attachment, attachment2) if f is not None]
            if supplied and not (cfg.extra_enabled and cfg.attachments_enabled):
                raise RequestError('Attachments are disabled by the administrator')
            result = await runtime.ask(guild_id=i.guild_id, channel_id=i.channel_id,
                user_id=i.user.id, private=private, question=question,
                json_output=json_output, web=web, role_ids=_role_ids(i.user), scope=scope,
                load_files=(lambda: read_files(supplied, cfg)) if supplied else None,
                progress=progress_writer(i.edit_original_response, json_output=json_output, can_deliver=can_deliver))
            if not can_deliver():
                return
            contents, attachments = render_reply(cfg, result, json_output=json_output)
            opts = {'allowed_mentions': mention_policy}
            if attachments:
                opts['attachments'] = file_objects(attachments)
            await i.edit_original_response(content=contents[0], **opts)
            for content in contents[1:]:
                if not can_deliver():
                    return
                await i.followup.send(content, ephemeral=private, allowed_mentions=mention_policy)
        except (BusyError, QuotaError, RequestError, AccessError) as exc:
            if can_deliver():
                await i.edit_original_response(content=str(exc), allowed_mentions=mention_policy)
        except ProviderError as exc:
            log.warning('Provider request failed; content redacted')
            if can_deliver():
                await i.edit_original_response(content=provider_error_text(exc), allowed_mentions=mention_policy)
        except Exception as exc:
            log.warning('Slash request failed type=%s', type(exc).__name__)
            if can_deliver():
                await i.edit_original_response(content='Service error.', allowed_mentions=mention_policy)

    @group.command(name='reset', description='Delete your local context in this channel')
    async def reset(i: discord.Interaction):
        if not await allowed(i):
            return
        try:
            runtime.reset(i.guild_id, i.channel_id, i.user.id)
            text = 'Local public and private conversation context cleared. Provider-side retention is separate.'
        except BusyError as exc:
            text = str(exc)
        await i.response.send_message(text, ephemeral=True, allowed_mentions=mention_policy)

    stats_lock = asyncio.Lock()

    @group.command(name='usage', description='Your daily generation-request count, not provider credits')
    async def usage(i: discord.Interaction):
        if not await allowed(i):
            return
        own, total = runtime.quota.counts(i.user.id)
        own_limit = str(cfg.user_daily_limit) if cfg.user_daily_limit else 'unlimited'
        total_limit = str(cfg.group_daily_limit) if cfg.group_daily_limit else 'unlimited'
        await i.response.send_message(
            f'Today: {own}/{own_limit} personal attempts. ' + (f'{total}/{total_limit} across this bot. ' if i.user.id == cfg.owner_id else '') +
            f'Reset timezone: {cfg.timezone_name}. This is not provider credits or the API bill.',
            ephemeral=True, allowed_mentions=mention_policy)

    @group.command(name='usage_stats', description='Owner-only aggregate API accounting; UTC days')
    @app_commands.describe(days='Enter 1, 7 or 30 (UTC); default 1', export='Attach anonymous daily CSV', detailed='Include percentiles and feature breakdown')
    async def usage_stats(i: discord.Interaction, days: int = 1, export: bool = False, detailed: bool = False):
        scope = await allowed(i)
        if scope is None:
            return
        if i.user.id != cfg.owner_id:
            await i.response.send_message('Owner only.', ephemeral=True, allowed_mentions=mention_policy)
            return
        if days not in (1, 7, 30):
            await i.response.send_message('Enter 1, 7 or 30 for days; default is today (UTC).', ephemeral=True, allowed_mentions=mention_policy)
            return
        if stats_lock.locked():
            await i.response.send_message('Accounting report is busy.', ephemeral=True, allowed_mentions=mention_policy)
            return
        async with stats_lock:
            await i.response.defer(ephemeral=True, thinking=True)
            try:
                report = await runtime.usage_meter.report_async(days, export)
                text = format_report(report, detailed=detailed)
                files = []
                if _utf16units(text) > 1750:
                    files.append(('usage-summary.txt', text.encode('utf-8')))
                    text = format_report(report) if detailed else 'API accounting summary attached.'
                if export:
                    files.append(('usage-daily.csv', report['csv']))
                if not still_allowed(getattr(i, 'channel', None), i.guild_id, i.channel_id, i.user, scope):
                    return
                await i.edit_original_response(content=text, attachments=file_objects(files), allowed_mentions=mention_policy)
            except Exception:
                await i.edit_original_response(content='Accounting unavailable; select a shorter period or try later.', allowed_mentions=mention_policy)

    @group.command(name='about', description='Bot and provider capabilities')
    async def about(i: discord.Interaction):
        if not await allowed(i):
            return
        cap = runtime.provider.capabilities
        def state(ok):
            return 'enabled' if ok else 'disabled'
        attachments = cfg.attachments_enabled and cfg.extra_enabled
        media = ('Native media profile: ' + ', '.join(sorted(cap.media_policy.mime_types)) + '.\n'
                 if attachments and cap.media_policy is not None else '')
        await i.response.send_message(
            f'**{name}** · provider: {display_name(cfg.provider)} · model: {display_name(cfg.model[:64])}\n'
            f'Text: yes; validated JSON: {state(cap.validated_json and cfg.json_enabled)}; '
            f'images: {state(cap.images and attachments)}; '
            f'remote documents: {state(cap.documents and attachments)}; '
            f'local text/XLSX: {state(attachments)}; '
            f'web search: {state(cap.web_search and cfg.search_enabled and cfg.extra_enabled)}; '
            f'YouTube transcript attempt: {state(cap.youtube and cfg.youtube_enabled and cfg.extra_enabled)}; '
            f'local tools: {state(cap.tools and cfg.local_tools_enabled)}; '
            f'streaming: {state(cap.streaming)}; '
            f'model-requested search: {state(cap.interactive_text and cap.model_requested_search and cap.web_search and cfg.extra_enabled and cfg.search_enabled and cfg.auto_search_tool_enabled and cfg.tool_max_rounds > 0)}; '
            f'history: {state(cfg.history_enabled)}; threads: {state(cfg.threads_enabled)}.\n'
            + media +
            'Models, endpoints and costs vary. Uploaded files may be sent to the provider. Do not submit secrets.',
            ephemeral=not cfg.about_public, allowed_mentions=mention_policy)

    @group.command(name='help', description='Commands, options and privacy')
    async def help_command(i: discord.Interaction):
        if not await allowed(i):
            return
        prefix = '/' + cfg.command_group
        thread_mode = 'Authorized active threads have separate context.' if cfg.threads_enabled else 'Thread interaction is disabled.'
        quote_mode = ('Reply to a message and mention me to include its visible text in the AI request. Quoted attachments are not downloaded.'
                      if cfg.reply_context_enabled else 'Quoted-message context is disabled.')
        reply_mode = 'Replying without a mention is enabled.' if cfg.reply_to_bot_enabled and cfg.message_content_intent else 'Directly mention the bot to ask questions.'
        await i.response.send_message(
            f'**{name} usage**\n'
            f'`{prefix} ask`: public/private reply, validated JSON, up to {cfg.attachment_max_count} '
            f'attachments ({cfg.attachment_max_bytes} bytes each), and web auto/on/off. {reply_mode}\n'
            f'`{prefix} reset` clears your local public and private context in this channel; '
            f'`{prefix} usage` shows attempt counts, not credits; `{prefix} about` lists capabilities.\n'
            f'Owner: `{prefix} usage_stats` accepts days 1/7/30 (UTC), detailed=true for percentiles, export=true for CSV.\n'
            f'{thread_mode} {quote_mode} Public and private conversations are isolated; remote attachment bytes are not kept in history. '
            'Capabilities depend on settings and the provider. Search, tools, and remote media may cause extra API calls. '
            'Avoid sensitive data. Local reset does not erase provider records.',
            ephemeral=True, allowed_mentions=mention_policy)

    bot.tree.add_command(group, guilds=guilds)
    return bot
