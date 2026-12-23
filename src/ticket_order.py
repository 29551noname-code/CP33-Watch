"""Single unpaid submission. No payment action, checkout endpoint, or stored viewer data."""
import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from paths import ASSETS as ROOT, STATE
from rules import URL, allowed
from tickets import FEE, people
JS=(ROOT/'unpaid.js').read_text(encoding='utf-8').strip()
# One persistent purchase lock covers both days and all copies for this Windows user.
LOCK=STATE/'order-attempt.lock'
ORDER_URL=URL['orders']
ENTRY=URL['xm']
def at(url,path):
    u=urlsplit(url)
    return u.scheme=='https' and u.netloc=='m.ecom.mgtv.com' and u.path==path
def isguide(url):
    return allowed('guideRoute',url)
def isorders(url):
    return at(url,'/order-list') and set(parse_qs(urlsplit(url).query)) <= {'idxFlag'}
def new_salt():return secrets.token_hex(16)
def valid_ref(ref):return isinstance(ref,str) and bool(re.fullmatch('(?:[0-9a-f]{64}){1,2}',ref))

class StopOrder(Exception):pass

class Order:
    def __init__(self,client,log,check,*,orders_tab=None,viewer_tab=None,days=(26,),count=1):
        self.c,self.log,self.check=client,log,check
        if days not in ((26,),(26,27)):raise ValueError('Unsupported dates')
        if count not in (1,2):raise ValueError('Unsupported ticket count')
        self.days=days
        self.count=count
        self.day=26 if days==(26,) else None
        if LOCK.is_file():
            record=LOCK.read_text(encoding='utf8',errors='replace')[:256]
            day=re.search(r'\bday=(26|27)\b',record)
            # Follow the order that was submitted, not a setting changed afterwards.
            bought=re.search(r'\btickets=([12])\b',record)
            self.count=int(bought[1]) if bought else 1
            if day and int(day[1]) in self.days:self.day=int(day[1])
            elif 'one attempt only' in record and 'day=' not in record:self.day=26
        self.salt=new_salt()
        self.reference=''
        self.stage=''
        self.flow_tab=None
        self.expires=0
        self.progress=lambda stage:None
        self.orders=orders_tab
        self.viewer=viewer_tab
    def page(self,t):
        return (self.c.info(t) or {}).get('url','')
    def js(self,t,action,wait=0):
        end=time.monotonic()+wait
        code=JS+'('+','.join(map(json.dumps,[action,self.salt,self.reference,self.days,self.day,self.count]))+')'
        while True:
            if action not in ('outcome','receipt'):self.check()
            r=self.c.evaluate(t,code,timeout=4)
            if isinstance(r,str) and len(self.days)>1:
                match=re.fullmatch(r'(chosen|verified|pending|paid|closed):(26|27)',r)
                if match:
                    status,day=match[1],int(match[2])
                    if (day not in self.days or self.day not in (None,day) or
                            status not in {'sku':('chosen',),'review':('verified',),
                                           'receipt':('pending','paid','closed')}.get(action,())):
                        return 'mismatch'
                    self.day=day
                    return status
                if r in ('chosen','verified','pending','paid','closed'):return 'mismatch'
            if isinstance(r,str) and r!='loading':return r
            # Any uncertain result for a mutating action is final.
            if action in ('submit','open') or (action=='sku' and r!='loading'):return 'uncertain'
            if time.monotonic()>=end:return 'loading' if r=='loading' else 'uncertain'
            time.sleep(.25)
    def refresh(self,t,which):
        addr=self.page(t)
        if not (isguide(addr) if which=='reference' else isorders(addr)):
            raise StopOrder('专用核验页已切换或关闭，已停止操作。')
        # The site appends tracking parameters after login. Validate the exact
        # product AND activity, then navigate only to our fixed public address.
        addr=URL['guideRoute'] if which=='reference' else ORDER_URL
        old=self.c.evaluate(t,'document.hidden && !document.querySelector("input:focus,textarea:focus") ? Math.floor(performance.timeOrigin) : null',timeout=3)
        if type(old) not in (int,float):raise StopOrder('专用核验页正在使用，未刷新。')
        self.check()
        if not self.c.navigate(t,addr):raise StopOrder('小芒核验页未打开。')
        # Guard against reading the same document after an incomplete navigation.
        end=time.monotonic()+6
        while time.monotonic()<end:
            new=self.c.evaluate(t,'Math.floor(performance.timeOrigin)',timeout=3)
            if type(new) in (int,float) and new>old:break
            time.sleep(.25)
        else:raise StopOrder('小芒核验页未刷新，不能确定当前状态。')
        return self.js(t,which,wait=8)
    def precheck(self):
        if LOCK.exists():raise StopOrder('已有提交记录，先核对订单，禁止重复提交。')
        r=self.refresh(self.viewer,'reference')
        if not valid_ref(r):raise StopOrder(f'不能确认{people(self.count)}已预选观演人，请在小芒查看。')
        self.reference=r
        if self.refresh(self.orders,'empty')!='empty':
            raise StopOrder('小芒订单列表非空或读取失败，停止自动下单以免重复。')
        self.log(f'只读核验完成，{people(self.count)}预选观演人已核实，全部订单为空。仅允许合计 {FEE*self.count} 元 {self.count} 张，提交一次，禁止付款。')
    def finish(self):
        if LOCK.exists():return
        for t in (self.viewer,self.orders):
            addr=self.page(t)
            if not (isguide(addr) if t==self.viewer else isorders(addr)):continue
            if self.c.evaluate(t,"document.hidden && !document.querySelector('input:focus,textarea:focus,.van-dialog,.van-popup--bottom')",timeout=3) is True:
                self.c.close_tab(t)
        remaining={x.get('targetId') for x in self.c.targets()}
        if not ({self.viewer,self.orders} & remaining):self.log('本次预选人与订单核验页已关闭。')
    def attempt(self,t):
        if LOCK.exists():raise StopOrder('发现已有提交记录，请核对小芒订单。')
        if self.stage:raise StopOrder('选票流程已经启动，不能重复打开。')
        if not valid_ref(self.reference) or self.page(t).split('?')[0]!=ENTRY:
            raise StopOrder('未确认活动和观演人。')
        self.log('检测到购买入口，核对可买场次 '+' / '.join(map(str,self.days))+' 日。')
        r=self.js(t,'open')
        if r=='noEntry':return 'gone'
        if r!='opened':raise StopOrder('购买入口不可用或页面变化，未提交。')
        self.flow_tab=t
        self.stage='sku'
        self.expires=time.monotonic()+90
        self.progress('sku')
        return self.advance(t)

    def advance(self,t):
        """Only resume the owned step. Never replay the entry or checkout click."""
        self.check()
        if (LOCK.exists() or t!=self.flow_tab or self.stage not in ('sku','review')
                or not valid_ref(self.reference) or time.monotonic()>=self.expires):
            raise StopOrder('选票或确认页已超时或变化，请核对小芒页面。')
        if self.stage=='sku':
            r=self.js(t,'sku',wait=1)
            if r=='loading':return 'waiting'
            if r=='noDay':
                self.stage=''
                return 'noDay'
            if r=='few':raise StopOrder('可选日期都不够 2 张，或账号限购 1 张，未提交。只买 1 张请在原页手动下单。')
            if r not in ('chosen','checkout'):
                raise StopOrder('选票信息无法确认或需要本人操作，未提交，请核对。')
            self.stage='review'
            self.progress('review')
            self.log('已进入选票流程，正在核对订单与预选人。')
        r=self.js(t,'review',wait=1)
        if r=='loading':return 'waiting'
        if r!='verified':
            raise StopOrder({'price':f'总金额与 {FEE*self.count} 元不符或金额无法确认。','mismatch':'订单活动或日期不符。','viewer':f'未能确认{people(self.count)}预选观演人。','qty':f'未能确认数量为 {self.count} 张。','agreement':'小芒要求先勾选购票协议。','blocked':'有弹窗、验证码或提交按钮不可用。','login':'小芒需要重新登录。'}.get(r,'未识别到可安全提交的确认订单页。')+'尚未点击提交，请接手。')
        if self.refresh(self.orders,'empty')!='empty':
            raise StopOrder('已有订单或无法排除重复下单，未提交，请核对。')
        self.check()
        if self.js(t,'review',wait=1)!='verified' or self.day not in self.days:
            raise StopOrder('页面或场次发生变化，未提交。')
        self.check()
        try:
            with LOCK.open('x',encoding='utf-8') as file:
                file.write(time.strftime('%Y-%m-%d %H:%M:%S')+f' day={self.day} tickets={self.count} one attempt only, verify orders before any further step\n')
                file.flush()
                os.fsync(file.fileno())
        except FileExistsError:raise StopOrder('已存在提交记录，请核对订单。')
        self.stage='submitted'
        self.log(f'已核对 {self.day} 日场次、数量、金额、观演人及空订单列表。已锁定唯一提交机会。')
        result=self.js(t,'submit')
        self.log('已单击提交订单。' if result=='clicked' else '未收到明确点击回执，不重复提交。')
        self.progress('submitted' if result=='clicked' else 'uncertain')
        outcome=self.js(t,'outcome',wait=1.5)
        if outcome=='paymentPage':self.progress('cashier')
        if outcome=='rejected':
            self.progress('rejected')
        return self.refresh(self.orders,'receipt')

