"""Local Discord instructions. The executable feature set is supplied by Runtime."""
import re


def display_name(name: str) -> str:
    # Treat operator-provided names as literal text, not Discord markdown or mentions.
    return re.sub(r"([\\`*_~|>\[\]#])", r"\\\1", name).replace("@", "@\u200b").replace("<", "<\u200b")


def feature_summary(cfg, features):
    """Report the shared result of operator settings and adapter support."""
    items = (
        ('文字', 'Text', features.text),
        ('本機文字／XLSX（唯讀分析）', 'local text/XLSX', features.local_files),
        ('圖片', 'images', features.images),
        ('遠端文件', 'remote docs', features.documents),
        ('網路搜尋', 'web search', features.search),
        ('模型主動搜尋', 'auto search tool', features.auto_search),
        ('YouTube 逐字稿（嘗試）', 'YouTube', features.youtube),
        ('JSON 驗證', 'JSON', features.json_output),
        ('明示讀取網址', 'Explicit link reading', features.read_links),
        ('模型選擇網址', 'Model link selection', features.auto_links),
        ('本機工具', 'local tools', features.tools),
        ('串流', 'streaming', features.streaming),
        ('對話記憶', 'history', cfg.history_enabled),
        ('討論串', 'threads', cfg.threads_enabled),
        ('引用文字', 'quotes', cfg.reply_context_enabled),
    )
    if cfg.ui_locale == 'zh-TW':
        return '｜'.join(zh + ('：開啟' if value else '：停用') for zh, _, value in items)
    links = ('Explicit link reading', 'Model link selection')
    return ' · '.join(en + (' ' if en in links else ': ') + ('enabled' if value else 'disabled')
                      for _, en, value in items)


def about_text(cfg, features, media_policy):
    zh = cfg.ui_locale == 'zh-TW'
    name, provider = display_name(cfg.bot_name), display_name(cfg.provider)
    model = display_name(cfg.model[:64]) + ('…' if len(cfg.model) > 64 else '')
    summary = feature_summary(cfg, features)
    media = ''
    if media_policy is not None and (features.images or features.documents):
        label = '原生媒體格式：' if zh else 'Native media profile: '
        media = label + ', '.join(sorted(media_policy.mime_types)) + '.\n'
    if zh:
        return (f'**我是 {name}**，使用 {provider} 的 {model}。\n'
                '我能協助問答與整理資料。模型回答可能有誤，請核對重要資訊。\n\n'
                f'**目前可用功能**\n{summary}\n{media}'
                '以上依本機設定及介面支援判斷。選項可見不代表可用，也無法證明模型已實測或免費。\n'
                f'文字與附件可能送往供應商。請用 `/{cfg.command_group} help` 查詢操作及隱私。')
    return (f'**I’m {name}** · provider: {provider} · model: {model}\n'
            'I can answer questions and organize information. Check important claims.\n\n'
            f'**Available here**\n{summary}\n{media}'
            'Options can appear when disabled. Status reflects settings and adapter support, '
            'without a live model or billing check. Text and files may reach the provider.\n'
            f'See `/{cfg.command_group} help` for commands and privacy.')


def help_text(cfg, features):
    name = display_name(cfg.bot_name)
    p = '/' + cfg.command_group
    default = str(cfg.public_default).lower()
    limit = f'{cfg.attachment_max_count} × {cfg.attachment_max_bytes} B'
    summary = feature_summary(cfg, features)
    replies = cfg.message_content_intent and cfg.reply_to_bot_enabled
    if cfg.ui_locale == 'zh-TW':
        state = lambda yes: '開啟' if yes else '停用'
        where = lambda yes: '頻道' if yes else '僅本人'
        ttl = f'閒置 {cfg.history_ttl_seconds} 秒到期' if cfg.history_enabled else '記憶停用'
        return (f'**{name} 使用指南** · `{p} help`\n'
                f'`{p} ask` 預設 `public={default}`（{where(cfg.public_default)}）。'
                '`public=false` 僅本人，`public=true` 發到頻道。\n'
                f'`{p} about` 顯示供應商、模型與功能（{where(cfg.about_public)}）。其他指令僅本人可見。\n'
                '已授權成員可直接提及我。一般訊息一律在頻道回覆。'
                f'明確標註本 Bot 的受管理身分組（{state(cfg.message_content_intent)}）需訊息內容權限。'
                f'未提及的文字回覆（{state(replies)}）另需開啟回覆且可核實是本 Bot 的訊息。\n\n'
                f'**設定與介面支援**（選項可見不代表可用或已實測）\n{summary}\n'
                f'`web=auto/on/off` 預設 auto。`json_output` 和 `read_links` 預設關閉。'
                f'支援時附件（{limit}）、搜尋、YouTube 和 JSON 可組合。'
                'YouTube 最多三片。逐片標示逐字稿狀態及說明來源。跳轉只定位原句，請核對語境。回覆 Bot 只引正文。影片回合不存入本機記憶。選用說明查詢會將影片 ID 送往 Google。\n'
                '即使未開啟取文，YouTube 影片與一般網頁也要分開提問。'
                '`read_links=true` 只讀本次問題的公開 HTTPS 網址，請勿同時附檔、用 JSON、強制搜尋或傳 YouTube。'
                '無正文時不呼叫模型，有正文最多一次。支援自選的提及或回覆可用一至兩次。'
                '每頁至多 1,800 字元，請核對來源，未截斷仍可能缺文。\n\n'
                f'`{p} reset` 清除本人在本頻道或串的公開與私人對話。兩者分開，{ttl}，重啟清空。'
                '引用限同頻道一則，須可讀，不下載引用附件。\n'
                '附件、引用、影片和取文只用於本輪，不帶入舊對話，也不開本機工具或自動搜尋。'
                '另需搜尋時請選 `web=on`，限支援的組合。這些問答與實際搜尋的問答都不存入本機記憶。'
                '追問請重新附檔、引用或提供連結。\n'
                f'`{p} usage` 今日提問數。僅擁有者可用 `{p} usage_stats` 查 1/7/30 天 UTC 用量，'
                '`detailed=true` 顯示明細，`export=true` 匯出匿名 CSV。\n'
                '私人只限制 Discord 顯示。文字、引用與附件可能外送並留存，重置不會刪除供應商紀錄。'
                '搜尋、工具、媒體或格式整理可能多次計費，請勿提交機密。')

    state = lambda yes: 'on' if yes else 'off'
    where = lambda yes: 'channel' if yes else 'private'
    ttl = f'{cfg.history_ttl_seconds}s idle' if cfg.history_enabled else 'history off'
    return (f'**{name}** · `{p} help`\n'
            f'`{p} ask` default `public={default}` ({where(cfg.public_default)}). '
            '`public=false` only you, `public=true` channel.\n'
            f'`{p} about` provider/model ({where(cfg.about_public)}). Others private.\n'
            'Mentions reply publicly. '
            f'Tag my managed role ({state(cfg.message_content_intent)}) with Message Content. '
            f'Replies ({state(replies)}) need access to my verified message.\n\n'
            f'**Settings** · No live check.\n{summary}\n'
            '`web=auto/on/off` (auto). `json_output`, `read_links` default off. '
            f'Combine supported files ({limit}), search, YouTube and JSON.\n'
            'Up to 3 videos. Check transcripts and cue links. Replies quote prose only. Optional Google lookup sends IDs.\n'
            'Ask about videos and pages separately. '
            '`read_links=true` reads public HTTPS pages here. No files, JSON, forced search or YouTube. '
            '0 calls without text, else ≤1. Reply/mention auto-pick uses one or two. '
            'Verify even unclipped text (1,800 chars/page).\n\n'
            f'`{p} reset` clears both chats here (channel/thread). '
            f'Public/private separate ({ttl}, lost on restart). '
            'Files, quotes, videos and page reads skip history and tools. Use `web=on` if supported. These turns and actual searches stay out of memory. Please reattach or cite again.\n'
            f'`{p} usage` attempts. Owner `{p} usage_stats` 1/7/30 UTC days, detailed=true, export=true (anonymous CSV).\n'
            'Privacy is Discord-only. Providers may retain text, quotes and files after reset. '
            'Tools, search, media and formatting can cost extra. Avoid secrets.')
