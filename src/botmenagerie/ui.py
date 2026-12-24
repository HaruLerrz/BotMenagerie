"""Local operator-controlled UI strings; never translate model content or raw errors."""
import re
import httpx


def parse_ui_locale(value):
    if value.lower() == 'zh-tw':
        return 'zh-TW'
    if value.lower() == 'en':
        return 'en'
    raise ValueError('UI_LOCALE must be zh-TW or en')


def ui(locale, en, zh):
    return zh if locale == 'zh-TW' else en


def search_note(locale, status):
    """Describe only returned metadata, even when the answer is a JSON file."""
    if status is None:
        return ''
    if status == 'urls_present':
        return ui(locale, 'Provider search sources', '供應商搜尋來源')
    explanations = {
        'empty': ('The provider returned no results.', '供應商查無結果。'),
        'missing': ('The provider search list is missing.', '供應商缺少搜尋清單。'),
        'unexpected_type': ('The search list has an unexpected type.', '搜尋清單格式異常。'),
        'entries_without_urls': ('Search entries contain no usable URLs.', '搜尋項目沒有可用網址。'),
    }
    return (ui(locale, *explanations.get(status, explanations['unexpected_type']))
            + ui(locale, ' Time-sensitive information remains unverified.', '時效資訊待確認。'))


# Controlled validation messages only. Never reflect arbitrary provider/body text.
VALIDATION_ZH = {
    'Wait for the current answer before resetting context.': '請等目前的回答結束後再清除對話。',
    'Not authorized': '你目前沒有使用權限。',
    'Invalid or disabled quoted-message context': '引用訊息無效或功能已停用。',
    'Invalid link reading option': '請檢查網址讀取選項。',
    'Invalid web mode': '搜尋模式無效。',
    'Public link reading is disabled by the administrator': '管理員尚未開放讀取公開網址。',
    'Link reading and JSON output cannot be combined': '讀取網址時請關閉 JSON 輸出。',
    'Ask about YouTube videos and web pages separately': '請將 YouTube 影片與一般網頁分開提問。',
    'Ask separately about links, attachments, JSON, search and YouTube':
        '請將網址讀取與附件、JSON、強制搜尋或 YouTube 解讀分開提問。',
    'Enter links separately with spaces between them': '無法確認網址邊界，請在連結之間加上空格，分開輸入。',
    'No public HTTPS links were found in the question': '問題中找不到可讀取的公開 HTTPS 網址。',
    'Fetched webpage text exceeds the configured request limit': '網頁摘錄超過本次內容上限，請減少網址或縮短問題。',
    'JSON output is disabled by the administrator': '管理員已停用 JSON 輸出。',
    'Attachments are disabled by the administrator': '管理員已停用附件。',
    'Ask about at most three YouTube videos at once': '每次最多詢問三支 YouTube 影片。',
    'YouTube processing is disabled by the administrator': '管理員已停用 YouTube 解讀。',
    'Web search is disabled by the administrator': '管理員已停用網路搜尋。',
    'This provider does not support web search': '目前的供應商不支援網路搜尋。',
    'This provider does not support YouTube processing': '目前的供應商不支援 YouTube 解讀。',
    'This provider does not support validated JSON': '目前的供應商不支援 JSON 驗證。',
    'Service is currently busy': '目前服務忙碌，請稍後再試。',
    'Cooldown in effect': '目前在冷卻時間內，請稍後再試。',
    'Use one attachment input route': '請使用單一附件輸入方式。',
    'This provider cannot process the attached media': '目前的供應商無法處理此附件格式。',
    'Combined question and attachments exceed limit': '問題與附件合計超過長度限制，請分批提交。',
    'Provider has no advanced request route': '目前的供應商不支援此進階功能。',
    'Provider does not support text requests': '目前的供應商不支援文字請求。',
    'Provider has no interactive text route': '目前的供應商不支援互動文字請求。',
    'System prompt and current question exceed context limit': '系統提示與本輪問題超過上下文限制，請縮短問題。',
    'Request too long after formatting. Shorten the question or attachments, '
    'or reset the conversation and try again.':
        '組合後的請求過長。請縮短問題、分批提交附件，或用 reset 清除對話後再試。',
    'Daily request limit reached': '今天的提問額度已用完。',
    'Invalid filename': '附件檔名無效。',
    'Unsupported text encoding': '不支援此文字編碼。',
    'XLSX parser is unavailable': '目前無法使用 XLSX 解析器。',
    'XLSX expands beyond safety limit': 'Excel 解壓後過大，請縮小檔案。',
    'Invalid XLSX': 'Excel 檔案格式無效。',
    'Attachment format does not match filename': '附件內容與副檔名不符。',
    'Invalid or oversized DOCX': 'DOCX 無效或過大。',
    'Invalid DOCX': 'DOCX 格式無效。',
    'Native media requires one or two attachments': '原生媒體請求需提供一至兩份附件。',
    'Invalid attachment': '附件無效。',
    'Empty attachment': '附件是空的，請重新附檔。',
    'This model profile does not enable the attached media format': '此模型設定未啟用該附件格式。',
    'Attachment exceeds provider media byte limit': '附件超過供應商的大小限制。',
    'Combined native media exceeds configured byte limit': '附件合計超過媒體大小限制。',
    'Too many attachments': '附件數量過多。',
    'Attachment exceeds configured byte limit': '附件超過設定的大小限制。',
    'Text attachment exceeds limit': '附件文字過長，請分批提交。',
    'Unsupported attachment type': '不支援此附件格式。',
    'Combined attachment text exceeds limit': '附件文字合計過長，請分批提交。',
    'Reply exceeds the configured attachment limit; ask for a smaller output.': '回覆超過附件大小限制，請縮小輸出範圍。',
    'Attachment exceeds 8 MiB': '每份附件最多 8 MiB。',
    'Unable to read attachment': '目前無法讀取附件。',
    'Attachment exceeds configured byte limit or is invalid': '附件無效或超過大小限制。',
}


def validation_text(exc, locale):
    msg = str(exc)
    if msg in VALIDATION_ZH:
        return ui(locale, msg, VALIDATION_ZH[msg])
    m = re.fullmatch(r'Question must be 1\.\.([0-9]{1,4}) characters', msg)
    if m:
        return ui(locale, msg, f'問題長度須為 1 至 {m[1]} 字。')
    m = re.fullmatch(r'At most ([12]) attachments are supported', msg)
    if m:
        return ui(locale, msg, f'每次最多 {m[1]} 份附件。')
    return ui(locale, 'Request could not be completed. Check input and settings.', '目前無法完成請求，請確認輸入與設定。')


# Classification never displays arbitrary exception text. Only fixed codes and valid HTTP statuses.
ERROR_TEXT = {
    'rate_limit': ('Provider rate limit or quota reached (429). Try later.', '上游請求頻率或額度受限（429），請稍後再試。'),
    'local_rate': ('Local request rate limit reached. Try later.', '目前已達本機請求頻率限制，請稍後再試。'),
    'auth': ('Provider authentication or permissions failed.', '上游金鑰或權限驗證失敗，請檢查設定。'),
    'payment': ('Provider payment or credit requirement (402).', '上游要求付費或額度不足（402），請檢查方案。'),
    'bad_request': ('Provider rejected the request or model configuration.', '上游拒絕請求或模型設定，請確認模型與參數。'),
    'unavailable': ('Provider service unavailable. Try later.', '上游服務暫時無法使用，請稍後再試。'),
    'timeout': ('Provider request timed out.', '上游請求逾時。'),
    'network': ('Provider network request failed.', '上游網路連線失敗。'),
    'empty_length': ('Output limit reached before visible text was returned. Ask a smaller question or review the output budget.', '已達輸出上限，但模型沒有回傳可顯示的文字。請縮小問題範圍或檢查輸出額度設定。'),
    'empty': ('Provider returned no visible text.', '上游沒有回傳可顯示的文字。'),
    'invalid_json': ('No complete JSON object was returned. Ask for a smaller output.', '未取得完整合法 JSON 物件，請縮小輸出範圍。'),
    'incomplete': ('Provider returned an incomplete or unexpected response.', '上游回傳不完整或格式異常。'),
    'refused': ('Provider did not complete the requested response.', '上游未完成此次回答。'),
    'unknown': ('AI provider request failed. Check settings or try later.', 'AI 服務暫時無法回答，請確認設定或稍後再試。'),
}


def provider_failure(exc):
    """Return a fixed diagnostic code and optional HTTP status; no raw upstream text."""
    msg = str(exc)
    m = re.fullmatch(r'(?:Provider|1min\.AI(?: model check)?) HTTP ([1-5][0-9]{2})', msg)
    if m:
        status = int(m[1])
        code = ('rate_limit' if status == 429 else 'auth' if status in (401, 403) else
                'payment' if status == 402 else 'timeout' if status == 408 else
                'bad_request' if status in (400, 404, 405, 413, 422) else
                'unavailable' if 500 <= status <= 599 else 'unknown')
        return code, status
    cause = exc.__cause__
    if isinstance(cause, (httpx.TimeoutException, TimeoutError)):
        return 'timeout', None
    if isinstance(cause, httpx.HTTPError):
        return 'network', None
    if msg == 'Provider local request rate exceeded':
        return 'local_rate', None
    if msg == 'Output limit reached before visible text was returned':
        return 'empty_length', None
    if msg in ('Provider returned an empty response', '1min.AI Unified response empty'):
        return 'empty', None
    if msg in ('Response reached the output token limit; JSON is incomplete', 'Model did not return a valid JSON object', 'Incomplete JSON formatting response', 'Incomplete JSON response'):
        return 'invalid_json', None
    if msg in ('Invalid link tool stream', 'Malformed link tool data', 'Incomplete link tool stream',
               'Invalid link selection', 'Invalid link response'):
        return 'incomplete', None
    if msg in ('Link request failed', 'Provider network request failed', '1min.AI network request failed', '1min.AI interactive network request failed'):
        return 'network', None
    if msg in ('Provider refused the request', 'Provider did not return a complete text response'):
        return 'refused', None
    if msg in ('Provider returned malformed JSON', 'Provider returned an unexpected response', 'Unexpected chat/completions response', 'Unexpected Anthropic Messages response', 'Unexpected Gemini response', 'Unexpected Bedrock Converse response', '1min.AI returned malformed JSON', '1min.AI unexpected response', 'Malformed interactive stream', 'Incomplete interactive stream', 'Incomplete or unexpected tool calls', '1min.AI Unified response unavailable'):
        return 'incomplete', None
    return 'unknown', None


def provider_error_text(exc, locale):
    code, status = provider_failure(exc)
    en, zh = ERROR_TEXT[code]
    return ui(locale, en + ' No automatic retry.', zh + ' 此請求不會自動重送。')
