import pytest
from botmenagerie.video_sources import model_text

video = 'AbCdEfGhI12'
direct = 'https://youtu.be/' + video
host = 'https://www.youtube.com/watch?'
by_id = host + 'v=' + video
@pytest.mark.parametrize('pre', ['list=red,green', "title=it's", "tag=a,b'c", 'title=重點,修訂'])
@pytest.mark.parametrize('tail', ['', ',120000', "'; print(rows[1:15])", '看這段'])
def test_split_query(pre, tail):
    url = host + pre + '&v=' + video
    assert model_text('欄位,' + url + tail) == '欄位,…' + tail
@pytest.mark.parametrize('url', [direct, by_id, host+'list=red', by_id+'&next=1'])
@pytest.mark.parametrize('case', ['csv', 'code', 'next', 'query'])
def test_neighbours(url, case):
    left, right, expect = {
       'csv':('rent,',',120000',',120000'),
       'code':("if link=='", "': rows[1:15]", "': rows[1:15]"),
       'next':('', ',120000,'+by_id+',150000',',120000,…,150000'),
       'query':('', ',120000,'+host+'x=A,B&v='+video+',150000',',120000,…,150000'),
    }[case]
    assert model_text(left+url+right)==left+'…'+expect
