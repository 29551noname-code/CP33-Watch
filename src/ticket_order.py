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
from background import IDLE_BEFORE_RELOAD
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
def valid_ref(ref):return isinstance(ref,str) and bool(re.fullmatch('[0-9a-f]{64}',ref))

class StopOrder(Exception):pass

class CheckFailed(StopOrder):
    # Only fixed local messages may be shown. Never pass through page text.
    def __init__(self,page,reason):
        self.page=page
        super().__init__(page+reason)

class LoginExpired(StopOrder):pass
class ExistingOrder(StopOrder):pass

VIEWER_FAILURES={
    'viewerMultiple':'显示多位观演人，请只预选一位并保存。',
    'viewerUnset':'还没有保存预选，请在小芒确认一位观演人。',
    'viewerFormat':'无法核对姓名或打码证件格式，请在小芒核对。不要发送证件信息。',
    'blocked':'有弹窗或验证，请在小芒处理后返回实时面板。',
    'loading':'还没完整显示已预选信息，请确认保存后再复查。',
    'wrong':'不是本次活动，请核对专用浏览器中的小芒页面。',
}

# The monitor displays these messages verbatim. Never include browser output.
SKU_FAILURES={
    'blocked':'选票页在前台、场次按钮被遮挡或页面需要验证。',
    'ambiguous':'票档或购票条件不明确，无法确定唯一可选场次。',
    'price':'无法核实活动名称或 108 元票价。',
    'qty':'无法核实只选中了一个场次、数量为 1 张。',
    'uncertain':'未收到选票操作的明确回执，不会重复点击。',
    'handoff':'无法确认选票按钮只会进入下一步。',
    'other':'无法识别本次选票页面，请核对活动和场次。',
    'unsafeNotice':'选票页出现无法核实的提示，请本人查看。',
    'soldOut':'小芒提示库存不足，未能确认余票。请核对小芒页面。',
    'repeat':'已操作过选票按钮，不会重复点击。',
    'mismatch':'选中的场次与本次购票目标不符。',
    'login':'选票时小芒要求重新登录。',
    'viewer':'选票时无法确认已预选的观演人。',
    'foreign':'页面已离开小芒。',
}

class ViewerChanged(StopOrder):
    """The single preset has changed during the current authorization."""


class Order:
    def __init__(self,client,log,check,*,orders_tab=None,viewer_tab=None,days=(26,)):
        self.c,self.log,self.check=client,log,check
        if days not in ((26,),(26,27)):raise ValueError('Unsupported dates')
        self.days=days
        self.day=26 if days==(26,) else None
        if LOCK.is_file():
            record=LOCK.read_text(encoding='utf8',errors='replace')[:256]
            day=re.search(r'\bday=(26|27)\b',record)
            if day and int(day[1]) in self.days:self.day=int(day[1])
            elif 'one attempt only' in record and 'day=' not in record:self.day=26
        self.salt=new_salt()
        self.reference=''
        self.session_viewer=''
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
        code=JS+'('+','.join(map(json.dumps,[action,self.salt,self.reference,self.days,self.day]))+')'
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
        viewer=which=='reference'
        page='预选页' if viewer else '订单页'
        def check_page():
            current=self.page(t)
            if at(current,'/login'):raise LoginExpired('小芒登录已过期，请在专用浏览器重新登录。')
            if not (isguide(current) if viewer else at(current,'/order-list')):
                raise CheckFailed(page,'已切换或关闭，请打开本次活动的页面。')
        # Activating the dashboard can complete before Chromium reports this tab hidden.
        # Wait locally only, never navigate an active page or retry a failed navigation.
        end=time.monotonic()+1.5
        while True:
            self.check()
            check_page()
            old=self.c.evaluate(t,'('+IDLE_BEFORE_RELOAD+') ? Math.floor(performance.timeOrigin) : null',timeout=3)
            if type(old) in (int,float):break
            if time.monotonic()>=end:
                raise CheckFailed(page,'仍在前台或有弹窗。请处理后切回同一窗口的实时面板，再复查。')
            time.sleep(.15)
        # Login may append tracking parameters. Discard them and request only the canonical page.
        addr=URL['guideRoute'] if viewer else ORDER_URL
        self.check()
        check_page()
        if not self.c.navigate(t,addr):raise CheckFailed(page,'未能刷新。请切回实时面板后再复查。')
        # Guard against reading the same document after an incomplete navigation.
        end=time.monotonic()+6
        while time.monotonic()<end:
            new=self.c.evaluate(t,'Math.floor(performance.timeOrigin)',timeout=3)
            if type(new) in (int,float) and new>old:break
            time.sleep(.25)
        else:raise CheckFailed(page,'加载超时，请等待页面恢复后再复查。')
        check_page()
        result=self.js(t,which,wait=8)
        check_page()
        return result
    def precheck(self):
        if LOCK.exists():raise StopOrder('已有提交记录，先核对订单，禁止重复提交。')
        r=self.refresh(self.viewer,'reference')
        if r=='login':raise LoginExpired('预选页需要登录，请在小芒登录后复查。')
        if not valid_ref(r):
            raise CheckFailed('预选页',VIEWER_FAILURES.get(r,'无法确认唯一预选人，请在小芒核对后复查。'))
        if self.session_viewer and self.session_viewer!=r:
            self.reference=''
            raise ViewerChanged('本次监测期间预选人已变化，已停止自动提交。请核对订单后重新设置。')
        result=self.refresh(self.orders,'empty')
        if result in ('existing','otherOrder'):
            raise ExistingOrder('已核实预选人，但小芒订单列表非空，请先查单。')
        if result=='login':raise LoginExpired('订单页需要重新登录。')
        if result!='empty':
            reason='有弹窗或验证，请在小芒处理。' if result=='blocked' else '未能确认“全部”列表为空，请先核对订单。'
            raise CheckFailed('订单页',reason)
        # A transient login failure can clear reference. Never silently rebind authorization.
        self.session_viewer=self.reference=r
        self.log('只读核验完成，唯一预选观演人已核实，全部订单为空。仅允许 108 元 1 张，提交一次，禁止付款。')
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
        if self.session_viewer and self.reference!=self.session_viewer:
            raise ViewerChanged('预选人已发生变化，停止自动操作。')
        if not valid_ref(self.reference) or self.page(t).split('?')[0]!=ENTRY:
            raise StopOrder('未确认活动和观演人。')
        self.log('检测到购买入口，核对可买场次 '+' / '.join(map(str,self.days))+' 日。')
        r=self.js(t,'open')
        if r=='noEntry':return 'gone'
        if r=='obstructed':return 'obstructed'
        if r!='opened':raise StopOrder('购买入口不可用或页面变化，未提交。')
        self.flow_tab=t
        self.stage='sku'
        self.expires=time.monotonic()+90
        self.progress('sku')
        return self.advance(t)

    def stock_rejected(self,t):
        if LOCK.exists() or self.page(t).split('?')[0]!=ENTRY:
            raise StopOrder('选票页面已变化，请核对订单。')
        self.stage=''
        self.flow_tab=None
        self.day=26 if self.days==(26,) else None
        # Recheck the same viewer and the order list before a new attempt.
        self.reference=''
        return 'stockRejected'

    def advance(self,t):
        """Only resume the owned step. Never replay the entry or checkout click."""
        self.check()
        if (LOCK.exists() or t!=self.flow_tab or self.stage not in ('sku','review')
                or not valid_ref(self.reference) or time.monotonic()>=self.expires):
            raise StopOrder('选票或确认页已超时或变化，请核对小芒页面。')
        if self.stage=='sku':
            r=self.js(t,'sku',wait=1)
            if r=='loading':return 'waiting'
            if r=='stockRejected':return self.stock_rejected(t)
            if r=='noDay':
                self.stage=''
                return 'noDay'
            if r not in ('chosen','checkout'):
                raise StopOrder(SKU_FAILURES.get(r,'无法识别当前选票状态。')+'程序未提交订单。')
            self.stage='review'
            self.progress('review')
            self.log('已进入选票流程，正在核对订单与预选人。')
        r=self.js(t,'review',wait=1)
        if r=='stockRejected':return self.stock_rejected(t)
        if r=='loading':return 'waiting'
        if r!='verified':
            raise StopOrder({'price':'总金额与 108 元不符或金额无法确认。','mismatch':'订单活动或日期不符。','viewer':'未能确认同一位预选观演人。','qty':'未能确认只有一张票。','blocked':'有弹窗、验证码或提交按钮不可用。','login':'小芒需要重新登录。'}.get(r,'未识别到可安全提交的确认订单页。')+'尚未点击提交，请接手。')
        if self.refresh(self.orders,'empty')!='empty':
            raise StopOrder('已有订单或无法排除重复下单，未提交，请核对。')
        self.check()
        if self.js(t,'review',wait=1)!='verified' or self.day not in self.days:
            raise StopOrder('页面或场次发生变化，未提交。')
        self.check()
        try:
            with LOCK.open('x',encoding='utf-8') as file:
                file.write(time.strftime('%Y-%m-%d %H:%M:%S')+f' day={self.day} one attempt only, verify orders before any further step\n')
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

