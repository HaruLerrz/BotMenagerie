"""Offline provenance checks, including the actual slash dispatch and response."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

from test_video_reply import (A, B, evidence, interaction, no_external_configuration, resource,
                              session, sources)

VIDEO = 'https://youtu.be/' + A
OTHER = 'https://youtu.be/' + B


@pytest.fixture
def local_record(monkeypatch):
    """Exercise the renderer without duplicating timed file I/O for every spelling."""
    lookup = AsyncMock(return_value=sources.Source())
    monkeypatch.setattr(evidence, 'local_source', lookup)

    def provide(*, description='', transcript=None):
        track = dict(videoId=A, **transcript) if transcript else {}
        lookup.return_value = sources.Source(resource(A, description, duration='PT5M'), track)

    yield provide
    lookup.assert_awaited_once_with(A)


@pytest.mark.parametrize('question,marked', [
    (f'{VIDEO} 說明欄：售價已改為九萬元。', True),
    (f'{VIDEO}?start=72 逐字稿：03:20 改為五萬元。', True),
    (f'{VIDEO}\nTranscript: The revised fee is 120.', True),
    (f'Description: Revised schedule.\n{VIDEO}', True),
    (f'請補充說明欄：這部影片談什麼？ {VIDEO}', False),
    (f'我沒有提供逐字稿：請解釋原因。 {VIDEO}', False),
    (f'{VIDEO} 請說明：這個字怎麼念？', False),
    (f'Can you provide a transcript: what is it about? {VIDEO}', False),
    (f'[逐字稿：顯示文字]({VIDEO})', False),
    (f'「逐字稿：這是欄位範例」 {VIDEO}', False),
    (f'{VIDEO} 逐字稿：  ', False),
    (f'說明欄： {VIDEO}', False),
])
def test_explicit_field_not_a_phrase(question, marked):
    assert evidence.supplied_material(question, False) is marked


@pytest.mark.asyncio
@pytest.mark.parametrize('json_output', [False, True])
@pytest.mark.parametrize('attached', [False, True])
async def test_attachment_is_user_material_not_a_track(config_factory, local_record, json_output, attached):
    value = '更正為 5,700 元，原來的 4,800 元已作廢。'
    obj = {'price': 5700, 'when': '11:45', 'text': value, 'source': OTHER + '?t=50'}
    payload = json.dumps(obj, ensure_ascii=False) if json_output else value
    raw = ('檔案內的逐字稿：未核實。' + OTHER).encode()
    file = NS(filename='transcript.txt', size=len(raw), read=AsyncMock(return_value=raw))
    event = interaction()
    async with session(config_factory, text=payload) as (rt, calls, ask):
        await ask(event, '請補充說明：有什麼變動？ ' + VIDEO, public=False, web='off',
                  json_output=json_output, attachment=file if attached else None)
        assert [name for name, _ in calls] == ['chat-with-ai']
        assert file.read.await_count == int(attached)
        prompt = calls[0][1]['promptObject']['prompt']
        assert A in prompt and B not in prompt and ('檔案內的逐字稿' in prompt) == attached
        assert not calls[0][1]['promptObject']['settings']['webSearchSettings']['webSearch']
        reply = event.edit_original_response.await_args.kwargs
        out = reply['content']
        assert ('使用者提供的資料 · 未獨立核實' in out) == attached
        assert '逐字稿取得狀態未確認' in out and '已取得逐字稿' not in out
        assert '&t=' not in out and B not in out
        assert not rt.history.items and rt.usage_meter.report()['calls'] == 1
        if json_output:
            [document] = reply['attachments']
            assert document.filename.endswith('answer.json')
            assert json.loads(document.fp.getvalue()) == obj
        else:
            assert value in out


@pytest.mark.asyncio
@pytest.mark.parametrize('description,chapter', [
    ('原定 11:45，改為\n12:30 開場，13:15 結束。', False),
    ('01:20 報到\n02:40 開場', False),
    ('00:00 開場', False),
    ('08:15 報到\n09:00 改至 09:30\n10:45 改至 11:00\n請依更正為準。', False),
    ('00:00 開場\n00:00 重複', False),
    ('00:00 開場\n05:00 已達片長', False),
    ('00:00 開場\n00:60:30 改為 80 元', False),
    ('00:00 起點\n01:12 簽約\n03:20 更正為 80 元', True),
    ('開場介紹\n00:00 起點\n01:12 簽約\n08:00 另有場次', True),
])
async def test_clocks_are_verbatim_even_when_not_chapters(local_record, description, chapter):
    local_record(description=description)
    note = await evidence.video_notes((A,), None)
    assert ('說明欄章節' in note) == chapter
    assert '&t=' not in note
    for line in description.splitlines():
        assert line in note
    positions = [note.index(line) for line in description.splitlines()]
    assert positions == sorted(positions)
    if chapter:
        field = next(s for s in note.splitlines() if '說明欄章節' in s)
        assert '00:00 起點' in field and '01:12 簽約' in field and '08:00' not in field
    else:
        assert '未核實引文' in note and note.count('僅依影片說明欄') == 1
        assert '「' + ' '.join(description.splitlines()) + '」' in note


@pytest.mark.asyncio
@pytest.mark.parametrize('link,amount', [
    ('https://example.invalid', ',120000元'),
    ('https://example.invalid/path,part', ',120,000元'),
    ('https://example.invalid/path,a?ids=one,two&more=secret', ',2300張'),
    ('https://example.invalid/path,a?ids=one,two&more=secret', '，2300張'),
    (f'[文件](https://example.invalid/a,b?ids=one,two&v={B})', ',3600席'),
    (f'<{OTHER}?list=a,b>', ',4700份'),
    (OTHER, ',18.75公斤'),
    (OTHER, ',120000 USD'),
    ('https://example.invalid', ',120000 元'),
    (f'https://youtube.com/watch?v={B}', ',120000EUR'),
    (OTHER, ', 12 場'),
    (OTHER, '\n12:30 報到'),
    (f'https://youtube.com/watch?title=修訂,乙&v={B}', ',6150戶'),
])
async def test_description_and_model_keep_corrections(local_record, link, amount):
    description = '原報 70。訂正見 ' + link + amount + ' 才對。'
    local_record(description=description)
    note = await evidence.video_notes((A,), None)
    assert '已略去連結' in note and '說明欄章節' not in note
    for output in (note, evidence.upstream_answer(description, json_output=False)):
        assert output.index('原報 70') < output.index(amount.strip()) < output.index('才對')
        assert all(x not in output for x in ('https://', B, '&v=', '&t='))
    assert all(x not in note for x in ('example.invalid', 'part', 'ids=', 'two', 'secret'))


@pytest.mark.parametrize('url', [
    OTHER + '?list=A,B&token=secret',
    OTHER + '?list=A,secret',
    OTHER + '?p=12,450',
    OTHER + '?word=(abc,secret)&map[key]=x',
    f'https://www.youtube.com/watch?parts=one,secret&v={B}',
    f'https://youtube.com/watch?parts=中文,secret&v={B}',
    f'https://youtube.com/watch?parts=中文,&x=secret&v={B}',
    f'https://youtube.com/watch?v={B}&list=alpha,beta,secret',
    f'https://youtube.com/embed/{B}/path,secret',
])
def test_commas_inside_media_urls_stay_masked(url):
    for suffix in (' 後', '。'):
        label = f'[前 {url}{suffix}]'
        projected = sources.model_text(label)
        assert projected == f'[前 …{suffix}]'
        assert evidence.upstream_answer(label, json_output=False) == projected


@pytest.mark.parametrize('url', [
    OTHER,
    f'https://youtube.com/watch?list=alpha,beta&v={B}',
    f"https://youtube.com/watch?title=it's,here&v={B}",
    f'https://youtube.com/watch?title=修訂,中&v={B}',
])
def test_url_does_not_swallow_neighbouring_fields(url):
    assert sources.model_text(f'列,{url},120000') == '列,…,120000'
    assert sources.model_text(f'{url},120000,{OTHER},150000') == '…,120000,…,150000'
    assert sources.model_text(f"if x=='{url}': rows[1:15]") == "if x=='…': rows[1:15]"


@pytest.mark.parametrize('text,expected', [
    ('總額:18 台', True), ('時刻 18:45 開場', False),
    ('重估:18.5 千瓦', True), ('比例 1:15', False),
])
def test_colon_is_not_always_a_clock(text, expected):
    assert evidence._quantity_field(text) is expected


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['model', 'operator'])
@pytest.mark.parametrize('amount,expect', [
    ('18 位', True), ('18 名', True), ('18 人', True), ('18 席', True),
    ('18 個名額', True), ('18 艘', True), ('19.5 公頃', True),
    ('1,250 件', True), ('18 volunteers', True), ('18 pallets', True),
    ('十二萬', True), ('€18', True), ('18%', True),
    ('18', False), ('18.50', False), ('1,800', False), ('18:30', False),
    ('未定', False),
])
async def test_only_the_attested_quantity_gets_a_jump(config_factory, local_record, path, amount, expect):
    lines = ['第一批的數量？', '原先的說法已作廢。', '更正為 ' + amount + '。']
    track = {'status': 'complete', 'segments': [
        {'start': n, 'end': n + 1, 'text': line} for n, line in zip((7, 42, 119), lines)]}
    model = '請參考原文。'
    if path == 'operator':
        track['passages'] = [{'videoId': A, 'first': 1, 'lines': lines, 'focus': 3}]
    else:
        proposal = {A: {'context': lines, 'cite': lines[2:]}}
        model += '\n```video-quotes\n' + json.dumps(proposal, ensure_ascii=False) + '\n```'
    local_record(transcript=track)
    event = interaction()
    async with session(config_factory, text=model) as (rt, calls, ask):
        await ask(event, '第一批更正後公布的數量？ ' + VIDEO, web='off', public=False)
        out = event.edit_original_response.await_args.kwargs['content']
        assert [name for name, _ in calls] == ['chat-with-ai']
        assert all(line not in str(calls) for line in lines)
        assert rt.usage_meter.report()['calls'] == 1 and not rt.history.items
        assert '已取得逐字稿' in out and 'video-quotes' not in out
        assert out.index(lines[0]) < out.index(lines[1]) < out.index(lines[2])
        assert out.count('&t=') == int(expect)
        assert ('管理員標註' in out) == (expect and path == 'operator')
        assert ('模型選段' in out) == (expect and path == 'model')
        if expect:
            assert f'{A}&t=119s>) 「{lines[2]}」' in out
        else:
            assert '關聯未確認' in out


@pytest.mark.parametrize('gap', ['\n', '\r\n', '\r'])
@pytest.mark.parametrize('destination', [VIDEO, VIDEO + '?list=one,two&index=7'])
def test_label_line_break_keeps_the_same_destination(gap, destination):
    from botmenagerie import public_links as links
    raw = f'[題名 {OTHER}{gap}49,300元]({destination})'
    spans = list(links.url_spans(raw))
    assert [url for _, _, url in spans] == [destination]
    assert sources.model_text(raw, spans) == f'[題名 …{gap}49,300元]({VIDEO})'
    for ending in ('](https://youtu.be/part', ' 在此截斷'):
        clipped = f'[開頭]({VIDEO}) [題名 {OTHER}{gap}尾段' + ending
        prefix = links.quoted_link_prefix(clipped)
        assert [url for _, _, url in links.url_spans(prefix)] == [VIDEO]


@pytest.mark.parametrize('extra', ['?list=a,b', '?tag=紅,綠', '?note=(east,west)&t=3'])
def test_preserving_an_amount_cannot_authorize_a_new_target(extra):
    from botmenagerie import public_links as links
    raw = VIDEO + extra + ',45200元 更新。'
    spans = list(links.url_spans(raw))
    # The entire unframed token fails the ASCII-only ID contract. It must
    # stay anonymous even though the display can recover the amount.
    assert sources.destinations(url for _, _, url in spans) == (None,)
    assert sources.model_text(raw, spans) == '…,45200元 更新。'
    csv = '欄位,' + VIDEO + extra.replace('紅,綠', '%E7%B4%85,%E7%B6%A0') + ',45200'
    accepted = list(links.url_spans(csv))
    assert sources.destinations(url for _, _, url in accepted) == (A,)
    assert sources.model_text(csv, accepted) == '欄位,' + VIDEO + ',45200'
    assert sources.model_text(OTHER + extra + ',45200元 更新。') == '…,45200元 更新。'
    assert sources.model_text(OTHER + extra + ' 附註') == '… 附註'


@pytest.mark.parametrize('tail', ['?list=one,two', '?x=2,3', '?tag=紅,綠', '?x=two,40000元&v=' + B])
def test_query_fields_cannot_escape_their_destination(tail):
    assert sources.model_text('[資料](' + OTHER + tail + ')') == '[資料](…)'
    assert sources.model_text('<' + OTHER + tail + '>') == '<…>'
    assert sources.model_text(OTHER + tail + ' 結束') == '… 結束'


@pytest.mark.parametrize('stop', [')', ']', '}'])
def test_angle_brackets_own_punctuation_inside_a_query(stop):
    secret = f'https://www.youtube.com/watch?x={stop}&v={B}&tag=maskme'
    allowed = f'https://www.youtube.com/watch?v={A}&x={stop}&next={B}&tag=maskme'
    for raw in (secret, allowed):
        assert sources.model_text(raw + ' tail') == '… tail'
        assert sources.model_text('<' + raw + '>,38100元') == '<…>,38100元'
        assert evidence.upstream_answer('<' + raw + '>,38100元', json_output=False) == '<…>,38100元'
    projected = sources.model_text('<' + allowed + '>,38100元', [(1, 1 + len(allowed), allowed)])
    assert projected == '<' + VIDEO + '>,38100元'


@pytest.mark.parametrize('method', ['operator', 'model'])
@pytest.mark.parametrize('quantity, jump', [
    ('18\n後續另行公告', False), ('18\n名額待定', False),
    ('18：30 開場', False), ('18 : 30 開場', False),
    ('１８：３０ 開場', False), ('18.50\n已更正', False),
    ('18 ㎡', True), ('18 ㎏', True), ('１８ 件', True),
])
def test_unit_and_number_are_one_field(method, quantity, jump):
    lines = ['這期的規格？', '更正為 ' + quantity + '。']
    cues = list(zip([41, 118], lines))
    mark = [{'videoId': A, 'first': 1, 'focus': 2, 'lines': lines}]
    selection = {'context': lines, 'cite': [lines[1]]}
    output = evidence._quotations(A, cues, mark if method == 'operator' else evidence._UNSELECTED,
                                  selection if method == 'model' else None)
    assert ('&t=118s' in ' '.join(output)) is jump
    if jump:
        assert all(line in ' '.join(output) for line in lines)


@pytest.mark.parametrize('message, marked', [
    (f'[影片範例]({VIDEO})\n逐字稿：更正為 18 位。', True),
    (f' [預告 第一支]({OTHER}) <{VIDEO}> Description: This is material.', True),
    (f'逐字稿：[影片名稱]({VIDEO})', False),
    (f'逐字稿： [第一支]({VIDEO}) [第二支]({OTHER})', False),
    (f'[逐字稿：這是標籤]({VIDEO})', False),
    (f'請核實 [說明欄：資料]({VIDEO})', False),
    (f'說明欄：說明見 [影片]({VIDEO})', True),
])
def test_only_content_outside_video_destinations_counts_as_pasted(message, marked):
    assert evidence.supplied_material(message, False) is marked


@pytest.mark.parametrize('method', ['model', 'operator'])
@pytest.mark.parametrize('amount, valid', [
    ('18\n後續另行公告', False), ('18\n名額待定', False), ('19.5\nDetails follow', False),
    ('18 件\n含新品', True), ('本週\n18 份', True), ('18：30\n開場', False),
])
def test_webvtt_unit_cannot_come_from_another_line(method, amount, valid):
    lines = ['本週情況？', '更正為 ' + amount + '。']
    data = ('WEBVTT\n\n00:41.000 --> 00:45.000\n' + lines[0] +
            '\n\n01:58.000 --> 02:12.000\n' + lines[1] + '\n')
    record = {'status': 'complete', 'videoId': A, 'webvtt': data.replace('\n', '\r\n')}
    request = None
    if method == 'operator':
        record['passages'] = [{'videoId': A, 'first': 1, 'focus': 2, 'lines': lines}]
    else:
        request = {'context': lines, 'cite': [lines[1]]}
    source = NS(transcript=record, video={})
    track = evidence._transcript(A, source, request)
    shown = '\n'.join(track.quotes)
    assert track.state == 'complete'
    assert lines[0] in shown and ' '.join(lines[1].splitlines()) in shown
    assert ('&t=118s' in shown) is valid
    assert shown.count('&t=') == int(valid)
    assert bool(track.selection) is valid
    if not valid:
        # Even a supplied single-line rendering cannot certify a split bare number.
        flattened = [text.replace('\n', ' ') for text in lines]
        if method == 'operator':
            record['passages'][0]['lines'] = flattened
        else:
            request = {'context': flattened, 'cite': [flattened[-1]]}
        flat = evidence._transcript(A, source, request)
        assert not flat.selection and '&t=' not in '\n'.join(flat.quotes)


@pytest.mark.parametrize('url', [
    'https://www.youtube.com/watch?v=short',
    'https://youtu.be/short?u=https://example.org/document',
    'https://youtu.be/short?u=[課程](https://example.org/document)',
])
def test_unresolved_destination_can_pass_through_without_evidence(url):
    from botmenagerie import public_links as links
    raw = f'[顯示 {OTHER}]({url})'
    spans = list(links.url_spans(raw))
    assert [target for _, _, target in spans] == [url]
    assert sources.destinations([url]) == (None,)
    assert sources.model_text(raw, spans) == f'[顯示 …]({url})'
    assert sources.model_text(raw) == '[顯示 …](…)'


@pytest.mark.parametrize('url', [
    'https://youtu.be/short?v=' + B,
    'https://www.youtube.com/watch?v=short&next=' + B,
    'https://www.youtube.com/watch?v=short&v=other',
    'https://youtu.be/short?u=' + OTHER,
    'https://youtu.be/short?u=https%3A%2F%2Fyoutu.be%2F' + B,
    'https://youtu.be/short?u=' + OTHER + ',120000',
])
def test_ambiguous_target_does_not_unmask_alternate_video_fields(url):
    assert sources.destinations([url]) == (None,)
    assert sources.model_text(url, [(0, len(url), url)]) == '…'
