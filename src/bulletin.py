"""Read the fixed public second-wave announcement. It cannot establish stock."""
import http.client
import re
import unicodedata
from contextlib import closing
from html.parser import HTMLParser
from paths import VERSION

_HOST='weibo.com'
_PATH='/2/detail/5378951611680550'
URL='https://'+_HOST+_PATH
_LIMIT=256*1024
_CHANNELS={
    'CPP':'www.allcpp.cn/allcpp/event/event.do?event=7454',
    '小芒':'d.tazai.com/zK-Qc',
    '携程':'t.ctrip.cn/jMy91EH',
    '奇谷米':'web.qigumi.com/share/goodsDetails?goods_id=300083295',
    '会员购':'show.bilibili.com/platform/detail.html?id=1008877',
    '支付宝':'u.alipay.cn/_4TV9CJjVCeLnJexBA428XM',
}

class _Post(HTMLParser):
    """Only accept one standalone post with its own author and public body."""
    _skip={'head','script','style','template','noscript','iframe','svg','aside','nav','footer'}
    _void={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

    def __init__(self):
        super().__init__()
        self.stack=[]
        self.sections={}

    def handle_starttag(self,tag,attrs):
        if tag=='br':self.handle_data('\n')
        if tag in self._void:return
        attrs=dict(attrs)
        classes=(attrs.get('class') or '').split()
        roles={c.split('__')[-1] for c in classes}
        scope=self.stack[-1][1] if self.stack else ''
        style=re.sub(r'\s+','',attrs.get('style') or '').lower()
        if (scope=='skip' or tag in self._skip or 'hidden' in attrs or attrs.get('aria-hidden')=='true'
                or 'display:none' in style or 'visibility:hidden' in style
                or any(re.search('comment|recommend|quoted|repost',c,re.I) for c in roles)):
            scope='skip'
        else:
            section=None
            if 'cardSingle' in roles:section='card'
            elif scope=='card' and 'name' in roles:section='author'
            elif scope=='card' and 'htmlText' in roles:section='body'
            if section:
                if section in self.sections:raise ValueError('公告内容不唯一')
                self.sections[section]=[]
                scope=section
        self.stack.append((tag,scope))

    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                break

    def handle_data(self,data):
        if self.stack and self.stack[-1][1] in ('author','body'):
            self.sections[self.stack[-1][1]].append(data)

    def text(self,section,compact=True):
        value=unicodedata.normalize('NFKC',''.join(self.sections.get(section,())))
        return re.sub(r'[\s\u200b\ufe0f]+','',value) if compact else value

def _parse(html):
    p=_Post()
    p.feed(html)
    p.close()
    t=p.text('body')
    heading='#CP33#COMICUP33SHANGHAI【第二波门票预约】'
    if (p.text('author')!='COMICUP囧猫娘' or not t.startswith(heading)
            or '2026上海动漫文化博览会' not in t or '12月26日-27日|国家会展中心(上海)' not in t
            or re.search(r'请先登录|访问频繁|操作频繁|安全验证|请完成验证|系统繁忙',t)
            or any(scope=='card' for _,scope in p.stack)):
        raise ValueError('未能核实主办方公告正文')
    # The unrelated 10:00–16:30 range is the giveaway collection window.
    times=re.sub(r'10:00[-—–~至]16:30','',t)
    if not re.search(r'\d{1,2}月\d{1,2}日\d{1,2}:\d{2}',times):
        raise ValueError('无法识别公告时间')
    expected=heading+'⏰#12月23日18:00#开启!'
    if (not t.startswith(expected) or times.count('18:00')!=1
            or re.search(r'\d{1,2}:\d{2}|\d{1,2}[点时](?:整|开售|开抢)|改期|推迟|延期|取消开售',times.replace(expected,''))):
        return {'verified':False}
    links=re.findall(r'【([^【】]{1,64})】\s*(?:https?://)?([a-zA-Z0-9.-]+\.[a-zA-Z]+/[\w./?&=%-]+)',
                     p.text('body',compact=False),re.ASCII)
    entries=[(label,url) for label,url in links if '预约' in label or '购票' in label]
    matched=len(entries)==len(_CHANNELS) and all(
        any(name in label and target==url for label,url in entries) for name,target in _CHANNELS.items())
    return {'verified':matched}

def _html(host,path,limit):
    # Direct HTTPS sends no saved credentials or cookies and never follows redirects.
    try:
        with closing(http.client.HTTPSConnection(host,timeout=5)) as conn:
            conn.request('GET',path,headers={'Accept':'text/html','Accept-Encoding':'identity',
                                               'User-Agent':'CP33Watch/'+VERSION})
            resp=conn.getresponse()
            if resp.status!=200:raise OSError('公告页暂不可用')
            if (resp.getheader('Content-Type','').split(';')[0].strip().lower()!='text/html'
                    or resp.getheader('Content-Encoding','identity').lower()!='identity'):
                raise ValueError('无法识别公告页格式')
            length=resp.getheader('Content-Length')
            if length is not None and not 0<int(length)<=limit:raise ValueError('公告页长度异常')
            raw=resp.read(limit+1)
            if len(raw)>limit or (length is not None and len(raw)!=int(length)):
                raise ValueError('未读到完整的受限长度公告')
    except http.client.HTTPException as exc:
        raise OSError('读取公告页失败') from exc
    return raw.decode('utf8')

def read():
    return _parse(_html(_HOST,_PATH,_LIMIT))
