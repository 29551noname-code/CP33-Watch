"""Verify Ctrip's public desktop WeChat handoff. It provides no stock signal."""
import codecs
from contextlib import closing
import http.client
from html.parser import HTMLParser
import re
import unicodedata

from paths import VERSION

_HOST='you.ctrip.com'
_PATH='/sight/shanghai2/159309042.html?poiType=66&scene=online'
URL='https://'+_HOST+_PATH
_LIMIT=192*1024
_CHUNK=16*1024

# Only the first event's own information and ticket blocks are relevant.
# qrcord is the spelling on the public Ctrip page.
_CHILDREN={
    'poiDetailPage':('baseInfoModule','moduleWrap'),
    'baseInfoModule':('baseInfoMain',),
    'baseInfoMain':('titleView','baseInfoContent'),
    'titleView':('title',),
    'baseInfoContent':('baseInfoItem',),
    'baseInfoItem':('baseInfoTitle','baseInfoText'),
    'moduleWrap':('mainModule',),
    'mainModule':('ticketModule',),
    'ticketModule':('qrcord',),
    'qrcord':('qrcordTitle','imgListView'),
    'qrcordTitle':('qrcordText',),
    'imgListView':('imgView',),
    'imgView':('imgTitle',),
}
_EXPECTED=[
    ('h1','上海·2026上海动漫文化博览会(CP33)'),
    ('baseInfoTitle','地址'),('baseInfoText','上海市青浦区徐泾镇崧泽大道333号'),
    ('baseInfoTitle','开放时间'),('baseInfoText','2026.12.26-2026.12.27'),
    ('qrcordText','扫码前往微信小程序,查看相关商品,开启便捷之旅!'),
    ('imgTitle','微信小程序'),
]
_TEXT={key for key,_ in _EXPECTED}
_IMAGE=re.compile(r'https://dimg[0-9]{2}\.c-ctrip\.com/images/[A-Za-z0-9_-]{8,80}\.(?:jpg|png)')
_VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
_SKIP={'head','script','style','template','noscript','iframe','svg','aside','nav','footer'}


class _Portal(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack=[]
        self.values=[]
        self.images=[]
        self.seen=set()
        self.done=False

    def handle_starttag(self,tag,attrs):
        if self.done:return
        attrs=dict(attrs)
        parent=self.stack[-1][1] if self.stack else ''
        classes=(attrs.get('class') or '').split()
        style=re.sub(r'\s+','',attrs.get('style') or '').lower()
        if (parent=='skip' or tag in _SKIP or 'hidden' in attrs or attrs.get('aria-hidden')=='true'
                or re.search(r'display:none|visibility:hidden|(?:^|;)opacity:0(?:[;!]|$)',style)
                or any(re.search('recommend|nearby|comment|related',c,re.I) for c in classes)):
            role='skip'
        elif not parent:
            role='poiDetailPage' if 'poiDetailPage' in classes else ''
        elif parent=='title' and tag=='h1':
            role='h1'
        elif tag=='img' and parent=='imgView' and 'qrcordImg' in classes:
            # Only verify the markup. Never request or decode a third-party image.
            self.images.append(attrs.get('src') or '')
            return
        else:
            role=next((c for c in _CHILDREN.get(parent,()) if c in classes),'skip')
        if role in ('poiDetailPage','baseInfoModule','ticketModule','qrcord','imgView'):
            if role in self.seen:
                self.values.clear()
                self.done=True
                return
            self.seen.add(role)
        if tag not in _VOID:self.stack.append((tag,role))

    def handle_data(self,data):
        if self.done or not self.stack:return
        role=self.stack[-1][1]
        if role in _TEXT:
            value=re.sub(r'\s+','',unicodedata.normalize('NFKC',data))
            if value:self.values.append((role,value))

    def handle_endtag(self,tag):
        if self.done:return
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]!=tag:continue
            if self.stack[i][1]=='ticketModule':self.done=True
            del self.stack[i:]
            break

    def verified(self):
        return (self.done and self.values==_EXPECTED and len(self.images)==1
                and _IMAGE.fullmatch(self.images[0]) is not None)


def read():
    # The desktop page includes a large unrelated guide. Stop when the first
    # ticket block closes, usually within 96 KiB, even for chunked responses.
    page=_Portal()
    decode=codecs.getincrementaldecoder('utf-8')()
    try:
        with closing(http.client.HTTPSConnection(_HOST,timeout=5)) as conn:
            conn.request('GET',_PATH,headers={'Accept':'text/html','Accept-Encoding':'identity',
                                              'User-Agent':'CP33Watch/'+VERSION})
            resp=conn.getresponse()
            if resp.status!=200:raise OSError('携程电脑页暂不可用')
            if (resp.getheader('Content-Type','').split(';')[0].strip().lower()!='text/html'
                    or resp.getheader('Content-Encoding','identity').lower()!='identity'):
                raise ValueError('无法识别携程电脑页格式')
            remaining=_LIMIT
            while remaining>0 and not page.done:
                block=resp.read(min(_CHUNK,remaining))
                if not block:break
                remaining-=len(block)
                page.feed(decode.decode(block))
    except http.client.HTTPException as exc:
        raise OSError('读取携程电脑页失败') from exc
    return {'verified':page.verified()}
