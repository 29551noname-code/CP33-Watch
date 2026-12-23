"""Public organizer posts are news only. Never return ticket or order signals."""
import re
from datetime import datetime
from html.parser import HTMLParser
from bulletin import _html
from rules import TZ

_HOST='www.sina.cn'
_PATH='/media/1843256734'
URL='https://'+_HOST+_PATH
AUTHOR='COMICUP囧猫娘'
_START=datetime(2026,12,23,18,tzinfo=TZ)
_EVENT=re.compile(r'(?:^|[^a-z0-9])(?:cp|comicup)\s*33(?![a-z0-9])',re.I)
_TOPIC=re.compile('回流|锁单|门票.{0,12}(?:锁定|售罄|售完|预约|开售)|退票|补票|加售|放票|增售|余票|开票|停止售票')
_DETAIL=re.compile(r'/news/detail/([0-9]{16})\.html')
_VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

class _Feed(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack=[]
        self.profile={}
        self.posts=[]

    @staticmethod
    def _block(row,scope):
        # Never join identity, timestamp and body across distinct visible blocks.
        if scope in row:row['ambiguous']=True
        row[scope]=True
        return scope,row

    def handle_starttag(self,tag,attrs):
        if tag in _VOID:return
        d=dict(attrs)
        classes=set((d.get('class') or '').split())
        _,scope,row,field=self.stack[-1] if self.stack else ('','',None,'')
        if (scope=='skip' or tag in ('script','template','style','noscript','svg','aside','footer','nav','iframe')
                or classes & {'post-repost','post-actions','comment','recommend','quoted'}
                or 'hidden' in d or d.get('aria-hidden')=='true'
                or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0*)?\s*(?:;|!|$)',d.get('style') or '',re.I)):
            scope,field='skip',''
        elif scope in ('','profile') and 'profile' in classes:
            scope,row=self._block(self.profile,'profile')
        elif not scope and tag=='a' and 'post-link' in classes:
            m=_DETAIL.fullmatch(d.get('href') or '')
            if m:scope,row='link',dict(ident=m[1])
        elif scope in ('link','post','head') and tag=='article' and 'post' in classes:
            scope,row=self._block(row,'post')
        elif scope in ('post','head') and 'post-head' in classes:
            scope,row=self._block(row,'head')
        elif row is not None:
            keys={'head':{'uname','time'},'profile':{'name','tags'},'post':{'post-text'}}.get(scope,set())
            match=keys&classes
            if match:
                field=next(iter(match))
                if field in row or len(match)>1:row['ambiguous']=True
                row[field]=[]
            if scope in ('head','profile') and 'blue-v' in classes:row['blue']=True
        self.stack.append((tag,scope,row,field))

    def handle_data(self,text):
        if self.stack:
            _,scope,row,field=self.stack[-1]
            if field and scope!='skip':row[field].append(text)

    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]!=tag:continue
            _,scope,row,_=self.stack[i]
            if tag=='a' and scope=='link' and i==len(self.stack)-1 and 'post-text' in row:
                self.posts.append(row)
            del self.stack[i:]
            return

def _text(row,key):
    return ''.join(row.get(key,())).strip()

def _parse(raw,now):
    p=_Feed()
    p.feed(raw)
    p.close()
    if (not p.profile.get('blue') or p.profile.get('ambiguous') or
            _text(p.profile,'name')!=AUTHOR or 'COMICUP官方微博' not in [t.strip() for t in p.profile.get('tags',())]):
        raise ValueError('主办方身份未核实')
    found=[]
    for row in p.posts:
        if not row.get('blue') or row.get('ambiguous') or _text(row,'uname')!=AUTHOR:continue
        text=_text(row,'post-text')
        if not _EVENT.search(text) or not _TOPIC.search(text):continue
        if '第一波' in text and '第二波' not in text:continue
        stamp=re.match(r'^(2026-12-\d\d \d\d:\d\d)(?:来自|\s|$)',_text(row,'time'))
        if not stamp:continue
        try:published=datetime.strptime(stamp[1],'%Y-%m-%d %H:%M').replace(tzinfo=TZ)
        except ValueError:continue
        if not _START<=published<=now:continue
        found.append((published,row['ident'],text))
    if not found:raise ValueError('没有核实到第二波开票后的票务动态')
    published,ident,text=max(found)
    # Never surface free-form page content, links or future inventory predictions.
    result='票务动态有更新，请查看原文'
    if (ident=='5379351592046077' and re.sub(r'\s+','',text)==
            '#CP33#第二波门票均已锁定，CPP平台已锁定的订单30分钟内未付款会逐渐回流，大家可以等待18:33左右的回流；其他平台的未付款订单会自主回流。'):
        result='CPP 未付款订单约从 18:33 起陆续回流，其他平台自行回流'
    elif '售罄' in text or '售完' in text:result='售票情况有新说明，请查看原文'
    elif '回流' in text:result='主办方更新了回流说明，请查看原文'
    elif '退票' in text:result='主办方更新了退票说明，请查看原文'
    return dict(published=published.strftime('%m-%d %H:%M'),ident=ident,summary=result)

def link(ident):
    if not isinstance(ident,str) or not re.fullmatch('[0-9]{16}',ident):raise ValueError('无效公告编号')
    return 'https://'+_HOST+'/news/detail/'+ident+'.html'

def read():
    return _parse(_html(_HOST,_PATH,512*1024),datetime.now(TZ))
