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
from .assets import AttachmentError, InputFile, MAX_ATTACHMENTS, MAX_FILE_BYTES, attachment_suffix
from .channel_policy import native_channel_allowed, policy_for
from .shutdown import close_once
from .request_safety import check_access
from .routing import (ChannelScope, HintCooldown, hint_destination, resolve_channel_scope,
                      strip_bot_mentions, resolve_reply_message, quote_payload, quote_readable,
                      managed_bot_role_mentions, directly_mentioned, is_own_message)
from .web_evidence import evidence_json
from .output import discord_tables, split_discord
from .ui import ui, search_note, provider_failure, provider_error_text, validation_text
from .config import DEFAULT_HINT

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
    tr = lambda en, zh: ui(cfg.ui_locale, en, zh)
    header = f'**{name} · {model}**'
    if reply.truncated:
        header += tr('\n(Output limit reached; ask to continue.)', '\n（已達輸出上限，可追問繼續。）')
    # Header length (including astral characters/escaping) is measured in UTF-16.
    limit = min(cfg.reply_chunk_units, 2000 - _utf16units(header) - 24)
    evidence = search_note(cfg.ui_locale, reply.search_status)
    if json_output:
        if reply.truncated:
            raise ProviderError('Incomplete JSON response')
        content, file = tr('Valid JSON object attached.', '合法 JSON 物件見附件。'), ('answer.json', reply.text.encode('utf-8'))
        files = [file]
        sidecar = search_attachment(reply)
        if sidecar:
            files.append(sidecar)
            content += '\n' + evidence + ' · search-sources.json'
    else:
        display = discord_tables(reply.text, locale=cfg.output_locale) if cfg.discord_table_format else reply.text
        suffix = '\n\n' + evidence if evidence else ''
        if reply.sources and evidence:
            suffix += '\n' + '\n'.join(f'<{url}>' for url in reply.sources)
        chunks = _split_text(display + suffix, limit, cfg.reply_max_parts) if limit > 0 else None
        if chunks:
            return ([f'{header}\n{chunk}' if len(chunks) == 1 else
                     f'{header} · {n}/{len(chunks)}\n{chunk}' for n, chunk in enumerate(chunks, 1)], [])
        content = tr('Full reply attached.', '完整回覆見附件。')
        if evidence:
            content += '\n' + evidence
        files = [('answer.txt', (reply.text + suffix).encode('utf-8'))]
    if any(len(data) > cfg.reply_file_max_bytes for _, data in files):
        raise RequestError('Reply exceeds the configured attachment limit; ask for a smaller output.')
    return [header + '\n' + content], files


def validate_attachments(attachments, cfg: Config | None = None):
    """Reject invalid metadata for the whole batch before any download."""
    max_count = min(cfg.attachment_max_count, MAX_ATTACHMENTS) if cfg else MAX_ATTACHMENTS
    max_bytes = min(cfg.attachment_max_bytes, MAX_FILE_BYTES) if cfg else MAX_FILE_BYTES
    if attachments and cfg and not (cfg.extra_enabled and cfg.attachments_enabled):
        raise RequestError('Attachments are disabled by the administrator')
    if len(attachments) > max_count:
        raise RequestError(f'At most {max_count} attachments are supported')
    for item in attachments:
        size = getattr(item, 'size', None)
        if type(size) is not int or size < 0:
            raise RequestError('Invalid attachment')
        if size == 0:
            raise RequestError('Empty attachment')
        if size > max_bytes:
            raise RequestError('Attachment exceeds 8 MiB' if max_bytes == MAX_FILE_BYTES
                               else 'Attachment exceeds configured byte limit')
        try:
            attachment_suffix(getattr(item, 'filename', None))
        except AttachmentError as exc:
            raise RequestError(str(exc)) from exc
    return max_bytes


async def read_files(attachments, cfg: Config | None = None) -> tuple[InputFile, ...]:
    """Read only explicitly supplied Discord attachments and recheck actual sizes."""
    max_bytes = validate_attachments(attachments, cfg)
    timeout = cfg.attachment_read_timeout_seconds if cfg else 30
    files = []
    for attachment in attachments:
        check_access()
        try:
            data = await asyncio.wait_for(attachment.read(), timeout=timeout)
        except (asyncio.TimeoutError, OSError) as exc:
            raise RequestError('Unable to read attachment') from exc
        check_access()
        if not isinstance(data, bytes) or len(data) > max_bytes:
            raise RequestError('Attachment exceeds configured byte limit or is invalid')
        if not data:
            raise RequestError('Empty attachment')
        files.append(InputFile(attachment.filename, data))
    return tuple(files)


def _role_ids(user):
    return {r.id for r in getattr(user, 'roles', [])}


def visible_hint(cfg: Config, guild, channel_id, user, *, parent_id=None) -> str | None:
    """Don't disclose a target channel the actor cannot actually view/use in Discord."""
    if guild is None or getattr(guild, 'unavailable', False):
        return None
    lookup = getattr(guild, 'get_member', None)
    if callable(lookup):
        try:
            latest = lookup(user.id)
            if latest is not None:
                if latest.id != user.id:
                    return None
                user = latest
        except Exception:
            return None
    if getattr(user, 'bot', False):
        return None
    destination = hint_destination(cfg, guild.id, channel_id, user.id, _role_ids(user), parent_id=parent_id)
    if destination is None:
        return None
    target = guild.get_channel(destination)
    try:
        if (target is None or getattr(target, 'id', destination) != destination
                or getattr(getattr(target, 'guild', guild), 'id', None) != guild.id):
            return None
        perms = target.permissions_for(user)
        if not perms.view_channel or not perms.send_messages:
            return None
    except (AttributeError, TypeError):
        return None
    template = cfg.wrong_channel_hint_template
    if template == DEFAULT_HINT:
        template = ui(cfg.ui_locale, DEFAULT_HINT, '{bot_name} 在 {channel} 等你喔！')
    return template.format(bot_name=display_name(cfg.bot_name), channel=f'<#{destination}>')


async def reply_to_this_bot(message, bot_id: int, *, message_type, http_exception) -> bool:
    """Follow only a same-channel explicit reply reference; never read another channel."""
    target = await resolve_reply_message(message, message_type=message_type)
    return is_own_message(target, bot_id)


def _matches_ask(interaction, command, public):
    """Reject unrecognised or ambiguous options before applying a public default.

    discord.py transforms known options but can silently discard unknown ones.
    Check the original group payload against this deployment's registered schema.
    """
    if type(public) is not bool:
        return False
    if not hasattr(interaction, 'data'):  # Direct callback without a Discord payload.
        return True
    try:
        data = interaction.data
        subcommand, = data['options']
        if (data['name'] != command.parent.name or subcommand['name'] != command.name
                or subcommand['type'] != 1):
            return False
        schema = {param.name: param.type.value for param in command.parameters}
        seen = set()
        for option in subcommand['options']:
            key = option['name']
            if key in seen or key not in schema or option['type'] != schema[key]:
                return False
            if schema[key] == 5 and type(option['value']) is not bool:
                return False
            if key == 'public' and option['value'] is not public:
                return False
            seen.add(key)
        return 'question' in seen
    except (KeyError, TypeError, ValueError):
        return False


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
    tr = lambda en, zh: ui(cfg.ui_locale, en, zh)
    zh = cfg.ui_locale == 'zh-TW'

    def channel_scope(channel, guild_id, channel_id, actor):
        scope = resolve_channel_scope(channel, guild_id, channel_id, actor,
                                      thread_type=getattr(discord, 'Thread', ()))
        if (scope is not None and scope.parent_channel_id is None
                and policy_for(cfg.guild_channel_policies, guild_id) is not None
                and not native_channel_allowed(channel, guild_id, channel_id, actor)):
            return None
        return scope

    def still_allowed(channel, guild_id, channel_id, actor, scope):
        # Recheck cached channel/role/thread state before each delivery.
        return (channel_scope(channel, guild_id, channel_id, actor) == scope
                and runtime.authorized(guild_id, channel_id, actor.id, _role_ids(actor), scope=scope))

    def request_permission(channel, guild, actor, scope):
        """Use a newer cache entry when present. A vanished known entry revokes access."""
        lookup = getattr(guild, 'get_member', None)
        find = getattr(guild, 'get_channel_or_thread', None)
        if not callable(find):
            field = 'get_thread' if scope.parent_channel_id is not None else 'get_channel'
            find = getattr(guild, field, None)
        seen_actor = seen_channel = False
        seen_bot = getattr(guild, 'me', None) is not None

        def allowed_now(*, quote=False):
            nonlocal seen_actor, seen_channel, seen_bot
            try:
                if guild is None or guild.id != scope.guild_id or getattr(guild, 'unavailable', False):
                    return False
                current = lookup(scope.actor_id) if callable(lookup) else None
                latest = find(scope.channel_id) if callable(find) else None
                me = getattr(guild, 'me', None)
                if ((seen_actor and current is None) or (seen_channel and latest is None)
                        or (seen_bot and me is None)):
                    return False
                seen_actor, seen_channel, seen_bot = current is not None, latest is not None, me is not None
                current = current if seen_actor else actor
                latest = latest if seen_channel else channel
                if (current.id != scope.actor_id or getattr(current, 'bot', False)
                        or getattr(latest, 'id', scope.channel_id) != scope.channel_id
                        or getattr(getattr(latest, 'guild', guild), 'id', None) != scope.guild_id
                        or not still_allowed(latest, guild.id, scope.channel_id, current, scope)):
                    return False
                if scope.parent_channel_id is None and callable(getattr(latest, 'permissions_for', None)):
                    for member in (current, me):
                        if member is not None:
                            perms = latest.permissions_for(member)
                            if not perms.view_channel or not getattr(perms, 'send_messages', True):
                                return False
                return not quote or quote_readable(latest, current, me)
            except Exception:
                return False
        return allowed_now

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
            label = tr(f'**{name} is answering…**', f'**{name} 正在回答…**') + ('\n' + preview if preview else '')
            try:
                await edit(content=label, allowed_mentions=mention_policy)
            except discord.HTTPException:
                pass
        return update

    def file_objects(files):
        return [discord.File(io.BytesIO(data), filename=filename) for filename, data in files]

    def describe_provider_error(exc):
        code, status = provider_failure(exc)
        log.warning('Provider request failed; code=%s status=%s; content redacted', code, status)
        return provider_error_text(exc, cfg.ui_locale)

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
            await close_once(self, runtime.close, super().close)

        async def on_ready(self):
            log.info('Bot connected: provider=%s, configured guild count=%d', cfg.provider, len(guilds))

        async def on_message(self, message):
            if message.guild is None or message.author.bot or message.webhook_id is not None or message.is_system() or self.user is None:
                return
            gid, cid, uid = message.guild.id, message.channel.id, message.author.id
            roles = _role_ids(message.author)
            role_mentions = managed_bot_role_mentions(message, self.user.id, content_enabled=cfg.message_content_intent)
            mentioned = bool(role_mentions) or directly_mentioned(message, self.user.id)
            reply_candidate = (message.reference and cfg.reply_to_bot_enabled and cfg.message_content_intent
                               and (message.content or '').strip())
            if not (mentioned or reply_candidate):
                return
            scope = channel_scope(message.channel, gid, cid, message.author)
            if scope is None:
                return  # Never send public guidance into an unusable thread.
            if not runtime.authorized(gid, cid, uid, roles, scope=scope):
                if mentioned:
                    if scope.parent_channel_id is None:
                        try:
                            for member in (message.author, message.guild.me):
                                perms = message.channel.permissions_for(member)
                                if not perms.view_channel or not getattr(perms, 'send_messages', True):
                                    return
                        except (AttributeError, TypeError):
                            return
                    hint = visible_hint(cfg, message.guild, cid, message.author, parent_id=scope.parent_channel_id)
                    if hint and hint_cd.allow(gid, cid, uid):
                        try:
                            await message.reply(hint, mention_author=False, allowed_mentions=mention_policy)
                        except discord.HTTPException:
                            log.debug('Wrong-channel hint could not be delivered')
                return
            permitted = request_permission(message.channel, message.guild, message.author, scope)
            if not permitted():
                return
            target = None
            needs_reference = cfg.reply_context_enabled if mentioned else reply_candidate
            if message.reference and needs_reference and permitted(quote=True):
                target = await resolve_reply_message(message, message_type=discord.Message)
            can_deliver = lambda: permitted(quote=target is not None)
            if not can_deliver():
                return
            replying = is_own_message(target, self.user.id)
            if not (mentioned or replying):
                return
            question = strip_bot_mentions(message.content or '', self.user.id, role_mentions)
            auto_links = bool(question and runtime.features.read_links
                              and (not message.reference or not cfg.reply_context_enabled or target is not None))
            quoted_context = None
            if message.reference and cfg.reply_context_enabled:
                quoted_context = quote_payload(message, target)
                if quoted_context is None and not replying:
                    if can_deliver():
                        try:
                            await message.reply(tr('I cannot read the referenced message text. Please paste the text and ask again.', '目前無法讀取你引用的訊息文字，請貼上原文後再問。'),
                                                mention_author=False, allowed_mentions=mention_policy)
                        except discord.HTTPException:
                            pass
                    return
            # Only a verified human quote can add candidates. A reply to a bot
            # can still supply fresh URLs in the user's own message.
            link_quote = bool(auto_links and quoted_context and target.author.bot is False
                              and getattr(target, 'webhook_id', False) is None
                              and callable(getattr(target, 'is_system', None)) and not target.is_system())
            question = question or (tr('Please analyze the attached files.', '請解讀這些附件。') if message.attachments else
                                    tr('Please explain the referenced message.', '請說明引用的訊息。') if quoted_context is not None else tr('Hello!', '你好！'))
            original = None
            try:
                validate_attachments(message.attachments, cfg)
                if len(question) > cfg.question_max_chars:
                    raise RequestError(f'Question must be 1..{cfg.question_max_chars} characters')
                if not can_deliver():
                    return
                original = await message.reply(tr(f'**{name} is thinking…**', f'**{name} 正在思考…**'), mention_author=False, allowed_mentions=mention_policy)
                if not can_deliver():
                    return
                result = await runtime.ask(guild_id=gid, channel_id=cid, user_id=uid,
                    private=False, question=question, role_ids=roles, scope=scope, quoted_context=quoted_context,
                    auto_links=auto_links, link_quote=link_quote,
                    access_check=can_deliver,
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
                error = validation_text(exc, cfg.ui_locale)
            except ProviderError as exc:
                error = describe_provider_error(exc)
            except Exception as exc:
                log.warning('Discord message handling failed type=%s', type(exc).__name__)
                error = tr('Service error.', '服務發生錯誤，請稍後再試。')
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
    group = app_commands.Group(name=cfg.command_group, description=tr(f'{cfg.bot_name} AI commands', f'{cfg.bot_name} AI 指令'))

    async def allowed(i):
        scope = channel_scope(getattr(i, 'channel', None), i.guild_id, i.channel_id, i.user)
        if scope is not None and runtime.authorized(i.guild_id, i.channel_id, i.user.id, _role_ids(i.user), scope=scope):
            permitted = request_permission(getattr(i, 'channel', None), i.guild, i.user, scope)
            if permitted():
                return scope, permitted
        hint = visible_hint(cfg, i.guild, i.channel_id, i.user, parent_id=scope.parent_channel_id) if scope is not None else None
        # Slash replies are private; don't share the public hint cooldown.
        await i.response.send_message(hint or tr('Not available in this channel or to this member.', '此指令僅開放指定頻道與授權成員。'),
                                      ephemeral=True, allowed_mentions=mention_policy)
        return None

    default_public = str(cfg.public_default).lower()

    @group.command(name='ask', description=tr('Ask the configured AI provider', '詢問 AI；請勿提交敏感資料'))
    @app_commands.describe(question=tr('Your question', '你的問題'),
                           public=tr(f'Show the reply publicly in this channel? Default: {default_public}',
                                     f'在頻道公開回覆嗎？省略時為 {default_public}'),
                           json_output=tr('Return a validated JSON object as an attachment', '輸出經驗證的 JSON 物件附件'),
                           attachment=tr('Optional image, document, spreadsheet or text file', '圖片、文件、試算表或文字附件（依供應商能力）'),
                           attachment2=tr('Optional second attachment', '第二份附件（選填）'), web=tr('Search mode: auto, on or off', '搜尋模式：自動、強制、不搜尋'),
                           read_links=tr('Read public HTTPS links in the question', '讀取問題內公開 HTTPS 網頁文字'))
    @app_commands.choices(web=[app_commands.Choice(name=tr('Automatic', '自動判斷'), value='auto'),
                               app_commands.Choice(name=tr('Force search', '強制搜尋'), value='on'),
                               app_commands.Choice(name=tr('No search', '不搜尋'), value='off')])
    async def ask(i: discord.Interaction, question: app_commands.Range[str, 1, cfg.question_max_chars],
                  public: bool = cfg.public_default,
                  attachment: discord.Attachment | None = None,
                  attachment2: discord.Attachment | None = None, web: str = 'auto',
                  json_output: bool = False, read_links: bool = False):
        grant = await allowed(i)
        if grant is None:
            return
        scope, can_deliver = grant
        if not _matches_ask(i, ask, public):
            await i.response.send_message(
                tr('Reopen the command and confirm visibility.', '請重新開啟指令並確認回覆可見性。'),
                ephemeral=True, allowed_mentions=mention_policy)
            return
        private = not public
        deferred = False

        async def admit():
            nonlocal deferred
            if not can_deliver():
                raise AccessError('Not authorized')
            await i.response.defer(ephemeral=private, thinking=True)
            deferred = True
            if not can_deliver():
                raise AccessError('Not authorized')

        try:
            supplied = [f for f in (attachment, attachment2) if f is not None]
            validate_attachments(supplied, cfg)
            result = await runtime.ask(guild_id=i.guild_id, channel_id=i.channel_id,
                user_id=i.user.id, private=private, question=question, on_admitted=admit,
                json_output=json_output, web=web, read_links=read_links, role_ids=_role_ids(i.user), scope=scope,
                access_check=can_deliver,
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
            return
        except (BusyError, QuotaError, RequestError, AccessError) as exc:
            error = validation_text(exc, cfg.ui_locale)
        except ProviderError as exc:
            error = describe_provider_error(exc)
        except Exception as exc:
            log.warning('Slash request failed type=%s', type(exc).__name__)
            error = tr('Service error.', '服務發生錯誤，請稍後再試。')
        if can_deliver():
            if deferred:
                await i.edit_original_response(content=error, allowed_mentions=mention_policy)
            else:
                await i.response.send_message(error, ephemeral=True, allowed_mentions=mention_policy)

    @group.command(name='reset', description=tr('Delete your local context in this channel', '清除自己在本頻道的本機對話'))
    async def reset(i: discord.Interaction):
        if not await allowed(i):
            return
        try:
            runtime.reset(i.guild_id, i.channel_id, i.user.id)
            text = tr('Local public and private conversation context cleared. Provider-side retention is separate.', '已清除本機公開與私人對話上下文；供應商留存紀錄另計。')
        except BusyError as exc:
            text = validation_text(exc, cfg.ui_locale)
        await i.response.send_message(text, ephemeral=True, allowed_mentions=mention_policy)

    stats_lock = asyncio.Lock()

    @group.command(name='usage', description=tr('Your daily generation-request count, not provider credits', '查詢今日個人提問次數'))
    async def usage(i: discord.Interaction):
        if not await allowed(i):
            return
        own, total = runtime.quota.counts(i.user.id)
        own_limit = str(cfg.user_daily_limit) if cfg.user_daily_limit else tr('unlimited', '無上限')
        total_limit = str(cfg.group_daily_limit) if cfg.group_daily_limit else tr('unlimited', '無上限')
        await i.response.send_message(
            tr(f'Today: {own}/{own_limit} personal attempts. ', f'今日個人提問：{own}/{own_limit} 次。') +
            (tr(f'{total}/{total_limit} across this bot. ', f'全服務：{total}/{total_limit} 次。') if i.user.id == cfg.owner_id else '') +
            tr(f'Reset timezone: {cfg.timezone_name}. This is not provider credits or the API bill.', f'重置時區：{cfg.timezone_name}。此為本機提問次數，非上游 Credits 或帳單。'),
            ephemeral=True, allowed_mentions=mention_policy)

    @group.command(name='usage_stats', description=tr('Owner-only aggregate API accounting; UTC days', '僅管理者：API 用量及匿名 CSV（UTC 日期）'))
    @app_commands.describe(days=tr('Enter 1, 7 or 30 (UTC); default 1', '輸入 1、7 或 30 天（UTC）；預設今日'), export=tr('Attach anonymous daily CSV', '附上匿名每日 CSV'), detailed=tr('Include percentiles and feature breakdown', '顯示百分位數與功能明細'))
    async def usage_stats(i: discord.Interaction, days: int = 1, export: bool = False, detailed: bool = False):
        grant = await allowed(i)
        if grant is None:
            return
        _, can_deliver = grant
        if i.user.id != cfg.owner_id:
            await i.response.send_message(tr('Owner only.', '僅限 Bot 管理者。'), ephemeral=True, allowed_mentions=mention_policy)
            return
        if type(days) is not int or days not in (1, 7, 30):
            await i.response.send_message(tr('Enter 1, 7 or 30 for days; default is today (UTC).', '天數請輸入 1、7 或 30；預設今日（UTC）。'), ephemeral=True, allowed_mentions=mention_policy)
            return
        if stats_lock.locked():
            await i.response.send_message(tr('Accounting report is busy.', '統計查詢進行中，請稍後再試。'), ephemeral=True, allowed_mentions=mention_policy)
            return
        async with stats_lock:
            await i.response.defer(ephemeral=True, thinking=True)
            try:
                if not can_deliver():
                    return
                report = await runtime.usage_meter.report_async(days, export)
                if not can_deliver():
                    return
                text = format_report(report, zh=zh, detailed=detailed)
                files = []
                if _utf16units(text) > 1750:
                    files.append(('usage-summary.txt', text.encode('utf-8')))
                    text = format_report(report, zh=zh) if detailed else tr('API accounting summary attached.', '完整 API 用量統計見附件。')
                if export:
                    files.append(('usage-daily.csv', report['csv']))
                if not can_deliver():
                    return
                await i.edit_original_response(content=text, attachments=file_objects(files), allowed_mentions=mention_policy)
            except Exception:
                if not can_deliver():
                    return
                await i.edit_original_response(content=tr('Accounting unavailable; select a shorter period or try later.', '目前無法取得統計，請縮短查詢期間或稍後再試。'), allowed_mentions=mention_policy)

    @group.command(name='about', description=tr('Bot and provider capabilities', '認識 Bot 及目前可用功能'))
    async def about(i: discord.Interaction):
        if not await allowed(i):
            return
        cap = runtime.provider.capabilities
        def state(ok):
            return tr('enabled', '開啟') if ok else tr('disabled', '停用')
        attachments = cfg.attachments_enabled and cfg.extra_enabled
        links = cfg.extra_enabled and cfg.url_read_enabled and cap.text
        automatic = links and cap.link_tool and callable(getattr(runtime.provider, 'complete_links', None))
        media = (tr('Native media profile: ', '原生媒體格式：') + ', '.join(sorted(cap.media_policy.mime_types)) + '.\n'
                 if attachments and cap.media_policy is not None else '')
        if zh:
            items = [
                ('文字', cap.text), ('JSON 驗證', cap.validated_json and cfg.json_enabled),
                ('圖片', cap.images and attachments), ('遠端文件', cap.documents and attachments),
                ('本機文字／XLSX（唯讀分析）', attachments),
                ('明示讀取網址', links), ('模型選擇網址', automatic),
                ('網路搜尋', cap.web_search and cfg.search_enabled and cfg.extra_enabled),
                ('YouTube 逐字稿（嘗試）', cap.youtube and cfg.youtube_enabled and cfg.extra_enabled),
                ('本機工具', cap.tools and cfg.local_tools_enabled), ('串流', cap.streaming),
                ('模型主動搜尋', cap.interactive_text and cap.model_requested_search and cap.web_search and cfg.extra_enabled and cfg.search_enabled and cfg.auto_search_tool_enabled and cfg.tool_max_rounds > 0),
                ('對話記憶', cfg.history_enabled), ('討論串', cfg.threads_enabled),
            ]
            content = (f'**{name}**\n供應商：{display_name(cfg.provider)}\n模型：{display_name(cfg.model[:64])}\n\n'
                       '**目前可用功能**\n' + '｜'.join(f'{label}：{state(ok)}' for label, ok in items) + '\n' + media +
                       '\n功能及費用依模型與端點而異。附件可能送往供應商，請勿提交機密資料。')
        else:
            content = (f'**{name}** · provider: {display_name(cfg.provider)} · model: {display_name(cfg.model[:64])}\n'
                       f'Text: {"yes" if cap.text else "no"}; validated JSON: {state(cap.validated_json and cfg.json_enabled)}; '
                       f'images: {state(cap.images and attachments)}; remote documents: {state(cap.documents and attachments)}; '
                       f'local text/XLSX: {state(attachments)} (read-only analysis); '
                       f'Explicit link reading {state(links)}. Model link selection {state(automatic)}. '
                       f'web search: {state(cap.web_search and cfg.search_enabled and cfg.extra_enabled)}; '
                       f'YouTube transcript attempt: {state(cap.youtube and cfg.youtube_enabled and cfg.extra_enabled)}; '
                       f'local tools: {state(cap.tools and cfg.local_tools_enabled)}; streaming: {state(cap.streaming)}; '
                       f'model-requested search: {state(cap.interactive_text and cap.model_requested_search and cap.web_search and cfg.extra_enabled and cfg.search_enabled and cfg.auto_search_tool_enabled and cfg.tool_max_rounds > 0)}; '
                       f'history: {state(cfg.history_enabled)}; threads: {state(cfg.threads_enabled)}.\n' + media +
                       'Models, endpoints and costs vary. Uploaded files may be sent to the provider. Do not submit secrets.')
        await i.response.send_message(content, ephemeral=not cfg.about_public, allowed_mentions=mention_policy)

    @group.command(name='help', description=tr('Commands, options and privacy', '操作指南與隱私提醒'))
    async def help_command(i: discord.Interaction):
        if not await allowed(i):
            return
        prefix = '/' + cfg.command_group
        if zh:
            thread_mode = '可用討論串的上下文各自獨立。' if cfg.threads_enabled else '目前停用討論串互動。'
            quote_mode = ('回覆訊息並標註 Bot，可將可讀取的引用文字納入提問；不下載被引用附件。'
                          if cfg.reply_context_enabled else '目前停用引用訊息功能。')
            reply_mode = '可直接回覆 Bot 的訊息。' if cfg.reply_to_bot_enabled and cfg.message_content_intent else '請直接標註 Bot 提問。'
            limit = f'{cfg.attachment_max_bytes / (1024*1024):g} MiB'
            content = (f'**{name} 使用指南**\n\n'
                       f'**聊天與提問**\n`{prefix} ask`：公開／私人回覆、JSON 驗證、最多 {cfg.attachment_max_count} 份附件（每份 {limit}）。'
                       f'搜尋可選自動、強制或不搜尋，依供應商能力而定。{reply_mode}\n'
                       f'{thread_mode}{quote_mode}\n'
                       '公開網址讀取預設關閉。啟用後可在 `ask` 勾選 `read_links`，僅讀取問題內的公開 HTTPS 網址。'
                       '無正文時不呼叫模型，取得正文時最多一次。支援自動選取時，標註或回覆中的網址可能觸發一至兩次模型請求。'
                       '每頁最多 1,800 字元。請查看文字來源與截斷提示，未截斷仍可能不完整。'
                       '請分開使用附件、搜尋、YouTube 和 JSON。\n\n'
                       f'**其他指令**\n`{prefix} reset`：清除自己的本機對話。\n'
                       f'`{prefix} usage`：今日個人提問次數。\n`{prefix} about`：目前可用功能。\n'
                       f'管理者可用 `{prefix} usage_stats` 查詢 1／7／30 天 UTC 用量；`detailed:true` 顯示明細，`export:true` 匯出 CSV。\n\n'
                       '**隱私提醒**\n公開與私人對話各自獨立；遠端附件原檔不保留於歷史紀錄。'
                       '文字與附件可能送往供應商，請勿提交敏感資料。搜尋、工具與遠端媒體可能額外消耗額度；本機重置不會清除供應商留存紀錄。')
            await i.response.send_message(content, ephemeral=True, allowed_mentions=mention_policy)
            return
        thread_mode = 'Authorized active threads have separate context.' if cfg.threads_enabled else 'Thread interaction is disabled.'
        quote_mode = ('Reply to a message and mention me to include its visible text in the AI request. Quoted attachments are not downloaded.'
                      if cfg.reply_context_enabled else 'Quoted-message context is disabled.')
        reply_mode = 'Replying without a mention is enabled.' if cfg.reply_to_bot_enabled and cfg.message_content_intent else 'Directly mention the bot to ask questions.'
        await i.response.send_message(
            f'**{name} usage**\n'
            f'`{prefix} ask`: public/private reply, validated JSON, up to {cfg.attachment_max_count} '
            f'attachments ({cfg.attachment_max_bytes} bytes each), and web auto/on/off. {reply_mode}\n'
            'Public links default off. When enabled, use `ask` with `read_links=true` for public HTTPS links in the question. '
            'No body costs zero model calls, readable text at most one. Supported mentions or replies with links '
            'can use one or two model calls. Check the source and length limit (1,800 characters per page). '
            'Even unclipped text may be incomplete. Use attachments, search, YouTube and JSON separately.\n'
            f'`{prefix} reset` clears your local public and private context in this channel; '
            f'`{prefix} usage` shows attempt counts, not credits; `{prefix} about` lists capabilities.\n'
            f'Owner: `{prefix} usage_stats` accepts days 1/7/30 (UTC), detailed=true for percentiles, export=true for CSV.\n'
            f'{thread_mode} {quote_mode} Public and private conversations are isolated; remote attachment bytes are not kept in history. '
            'Capabilities depend on settings and the provider. Search, tools, and remote media may cause extra API calls. '
            'Avoid sensitive data. Local reset does not erase provider records.',
            ephemeral=True, allowed_mentions=mention_policy)

    bot.tree.add_command(group, guilds=guilds)
    return bot
