"""CP33 local background monitor. App-owned Edge or Chrome profile."""
import secrets,os,time,json,threading,subprocess
from paths import command,VERSION
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime
from email.utils import parsedate_to_datetime
from rules import (BASE,ROOT,END,URL,SHORT,NAMES,B,XM,TZ,Signal,Watch,DAYS,B_TARGETS,XM_TARGETS,
                   b_status,xiaomang,eligible,channel,period,allowed,positive_stock)
from report import stamp,update
import ticket_order as order
import bulletin
import organizer_feed
import trip_portal
import release_check
import stream
from background import Browser, open_missing, deadline

STOP=BASE/'STOP'
OLD=BASE/'interrupt'
POPUP_TAGS=frozenset({'b-check_label','xm-candidate','pending','stock-cpp','stock-trip','stock-qgm'})
SOURCES=(ROOT/'sources.js').read_text(encoding='utf8')
BJS=(ROOT/'bili.js').read_text(encoding='utf8')
B_LOCAL=BJS.replace('const inspectOnly=false;', 'const inspectOnly=true;',1)
if B_LOCAL==BJS:raise RuntimeError('Missing read-only Bilibili page check')

def retry_after(value,now):
    if not isinstance(value,str):return 0
    raw=value.strip()
    if raw.isascii() and raw.isdigit():
        return min(int(raw),86400*365) if len(raw)<12 else 86400*365
    try:
        dt=parsedate_to_datetime(raw)
        return max(0,dt.timestamp()-now) if dt.tzinfo else 0
    except (TypeError,ValueError,OverflowError,OSError):return 0

def prior_b_pause(previous):
    # Preserve the cooldown on restart. Older releases did not distinguish HTTP
    # throttling from a challenge, so require a new, user-verified page for those.
    entry=(previous.get('sources') or {}).get('b') or {}
    gate=previous.get('b_pause')
    if (isinstance(gate,dict) and type(gate.get('manual')) is bool and
            type(gate.get('stamp')) is int and type(gate.get('until')) in (int,float)
            and 0<=gate['until']<10**12 and gate['stamp']>=0):
        return {k:gate[k] for k in ('manual','stamp','until')}
    if entry.get('text')=='平台限制访问或要求验证，已停止该来源的自动请求':
        return dict(manual=True,stamp=int(previous.get('epoch',time.time())*1000),until=0)
    return None
_probe=(ROOT/'return_state.js').read_text(encoding='utf8').strip()
if not _probe.endswith(')()'):raise RuntimeError('Unexpected Xiaomang probe')
ACK_NOTICE=_probe[:-2]+'('+json.dumps(DAYS)+',__CP33_STAMP__)'
XM_ENTRY_MAX_AGE=45
SIDE_TICKETS=frozenset({'qgm','trip','cpp'})
PUBLIC_PAGES=frozenset({'organizer','returns','wechat','release'})
LOCAL_CHECK_S=3
XJS="""(()=>{const r="""+_probe[:-2]+'('+json.dumps(DAYS)+""");
const p=document.querySelectorAll('.ticket-content-box .guide-box .right .btn');
r.preset=p.length===1&&p[0].getClientRects().length>0&&p[0].innerText.trim()==='已设置';
r.http=performance.getEntriesByType('navigation')[0]?.responseStatus||0;
r.limited=[401,403,412,429].includes(r.http)||/操作频繁|请求过于频繁|访问过于频繁|访问频繁/.test(document.body?.innerText?.slice(0,260)||'');
r.notice=document.querySelector('.ticket-sale .btn-subtitle')?.innerText.trim().slice(0,48)||'';
return r;})()"""
IDLE="""document.hidden && !document.querySelector('input:focus,textarea:focus,[contenteditable=true]:focus,.van-dialog,.van-popup--bottom,[role=alertdialog]')"""
XTEXT={'delisted':'已下架 · 按钮不可用','disabled':'购买按钮不可用','restocking':'备货中',
       'closed':'当前不可选','entry':'入口变化，两天票档待核对','selected':'选票框显示可选',
       'login':'需要登录','blocked':'需要本人核验','schedule':'出现开售时间','unknown':'无法识别，已停止自动操作'}
class Done(Exception):pass
class Pause(Exception):pass
class LoginRequired(Pause):pass
class BadRead(Exception):pass

def log(msg):
    with (BASE/'events.log').open('a',encoding='utf8') as file:
        print(stamp(),msg,file=file,flush=True)

def popup(text,urgent=False,dry=False):
    """A frozen GUI process may not have stdio. Verify a local acknowledgement."""
    token=secrets.token_hex(12)
    receipt=BASE/('notify-'+token)
    try:
        args=command('--alert',text,token)
        if urgent:args.append('--payment')
        if dry:args.append('--test-window')
        child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        until=time.monotonic()+6
        while time.monotonic()<until:
            if receipt.is_file():
                receipt.unlink(missing_ok=True)
                return True
            if child.poll() is not None and not receipt.exists():break
            time.sleep(.06)
    except OSError:pass
    return False

def verify(h):
    return bool(h and h.get('connected') and h.get('runtime')=='cp33-local' and h.get('isolated') is True)

def mod(f):
    return f.stat().st_mtime_ns if f.is_file() else 0

def valid_label(v):
    return isinstance(v,dict) and bool(v.get('state')) and isinstance(v.get('stamp'),int)

def daily(k,down=False):
    return period(k,datetime.now(TZ).hour,down)

class Live:
    def __init__(self,c,tabs,submit,db=BASE/'history.sqlite',*,authorization=None,recheck=None):
        self.c,self.tabs,self.submit=c,tabs,submit
        self.authorization,self.recheck=authorization,recheck
        self.old=mod(OLD)
        self.state=dict(phase='启动检查',automatic='等待核对' if submit else '只读模式',
             orders='未核验',last_alert='暂无',sources={},pid=os.getpid())
        self.db=Watch(str(db),120)
        self.od=order.Order(c,log,self.check,orders_tab=tabs['orders'],viewer_tab=tabs['guideRoute'],days=DAYS)
        self.state.update(days=list(DAYS),ticket_limit=1,version=VERSION)
        self.od.progress=self.checkout_progress
        self.tracking=False
        self.receipt_checks=0
        self.cashier=False
        self.receipt_at=0
        self.confirmed=''
        self.continuing=False
        self.target=tabs['xm']
        self.held=False
        self.end_now=False
        self.hold_reason=''
        self.next={k:0 for k in ['orders','xm','b','feed','qgm','trip','cpp','organizer','returns','wechat']}
        self.next['release']=time.time()+20
        self.fail={}
        self.b_unverified=0
        self.b_last=''
        self.b_strikes=0
        self.b_resume_slow=0
        self.stock_seen=set()
        self.page_stamp={}
        self.page_due={}
        self.verified_stamp={}
        self.verified_pages={}
        self.page_rows={}
        self.alerted={}
        self.x_refresh=0
        self.x_link=time.time()+900
        self.x_old=None
        self.x_ready=0
        self.x_review_blocked=False
        self.check_problem=''
        self.x_orders=0
        self.x_entry=0
        self.x_auto='等候核验'
        self.x_stock_wait=0
        self.x_recent=0
        self.x_disabled=''
        self.extra={}
        self.started={}
        self.reopened={}
        self.jobs={}
        self.restore_lock=c.restore_lock if isinstance(c,Browser) else threading.Lock()
        self.pool=None
        self.last_valid={}
        self.local_dirty=False

    def check(self):
        if isinstance(self.c,Browser) and not self.c.pipe.alive:
            self.state['note']='专用浏览器已断开，请重新启动 CP33 Watch'
            raise Done()
        if self.end_now or STOP.exists() or mod(OLD)!=self.old or time.time()>=END:raise Done()
    def wait(self,delay):
        until=time.monotonic()+delay
        while True:
            self.check()
            left=until-time.monotonic()
            if left<=0:return
            time.sleep(min(.45,left))
    def enabled(self):
        return self.submit and (self.authorization is None or self.authorization.is_set())

    def setup_step(self):
        if self.tracking or self.held or order.LOCK.exists():return 'locked'
        if not self.submit:return 'read'
        if not self.x_orders or time.time()-self.x_orders>2100:return 'login'
        if (self.x_review_blocked or self.fail.get('xm') or not order.valid_ref(self.od.reference) or
                self.x_ready<=0 or time.time()-self.x_ready>=1800):return 'viewer'
        return 'ready'

    def save(self):
        step=self.setup_step()
        if step!=self.state.get('setup_step'):
            self.state['setup_revision']=self.state.get('setup_revision',0)+1
        self.state.update(time=stamp(),epoch=time.time(),chosen_day=self.od.day,submit_enabled=self.enabled(),
                          setup_step=step,setup_pending=self.submit and not self.enabled())
        self.state['next']={k:(None if t==float('inf') else int(t)) for k,t in self.next.items()}
        if self.x_refresh and self.next['xm']!=float('inf') and not self.fail.get('xm'):
            self.state['next']['xm']=round(self.x_refresh,3)
        for k,due in self.page_due.items():
            if self.next[k]!=float('inf') and k not in self.fail:
                self.state['next'][k]=round(due,3)
        if self.state['next']['b'] is not None:self.state['next']['b']=round(self.next['b'],3)
        if (self.state.get('b_pause') or {}).get('manual'):self.state['next']['b']=None
        update(self.state)
    def alert(self,tag,msg,period_s=900):
        prev=self.alerted.get(tag)
        if prev and prev[0]==msg and time.time()-prev[1]<period_s:return True
        # Unknown pages, announcements, sale timers, verification/errors and
        # an unconfirmed payment screen are panel-only, including on restart.
        if tag not in POPUP_TAGS:
            self.alerted[tag]=(msg,time.time())
            log('静默记录 '+msg)
            self.state['note']=stamp()+' '+msg
            return True
        log('提醒 '+msg)
        self.state['last_alert']=stamp()+' '+msg
        self.save()
        if popup(msg,urgent=tag=='pending'):
            self.alerted[tag]=(msg,time.time())
            return True
        log('桌面窗口未确认')
        self.state['last_alert']+='（未确认桌面提醒）'
        self.save()
        return False
    def record(self,k,msg,state='ok',link=None,increment=True):
        source=self.state['sources']
        prev=source.get(k,{})
        count=prev.get('count',0)+int(increment)
        if prev.get('text')!=msg or prev.get('state')!=state or (increment and (count<=3 or count%40==0)):
            log(f'{NAMES[k]} [{count}] {msg}')
        if k!='b' and prev.get('text')!=msg:self.alerted.pop('change-'+k,None)
        source[k]={'time':stamp(),'count':count,'state':state,'text':msg,'link':link or URL[k]}
        if increment:
            now=time.time()
            source[k]['last_ok']=stamp(now)
            source[k]['last_ok_epoch']=now
            if k in self.last_valid:
                source[k]['gap_s']=round(now-self.last_valid[k],2)
            self.last_valid[k]=now
        elif prev.get('last_ok'):
            source[k]['last_ok']=prev['last_ok']
            if 'last_ok_epoch' in prev:source[k]['last_ok_epoch']=prev['last_ok_epoch']
            if 'gap_s' in prev:source[k]['gap_s']=prev['gap_s']
        self.local_dirty=increment or prev.get('state')!=state or prev.get('text')!=msg
    def health(self):
        if not verify(self.c.health()):raise BadRead('CP33 专用浏览器连接中断')
    def read(self,k,js,timeout=5):
        self.check()
        return self.c.evaluate(self.tabs[k],js,timeout=timeout)
    def ensure(self,k):
        d=self.c.info(self.tabs[k])
        # Chrome sometimes drops a local tab-info lookup during a navigation.
        # Retry only that read, never a site request, a click or an order.
        if not d:
            self.wait(.25)
            self.health()
            d=self.c.info(self.tabs[k])
        if not d:raise BadRead('专用监测页未连接')
        url=d.get('url','')
        if allowed(k,url):return
        u=urlsplit(url)
        if u.hostname=='m.ecom.mgtv.com' and u.path=='/login':
            raise LoginRequired('小芒需要登录，请在 CP33 专用浏览器完成后返回原页')
        if (k=='cpp' and u.scheme=='https' and u.netloc=='cp.allcpp.cn' and u.path=='/'
                and self.read(k,"document.body?.innerText.includes('登录')") is True):
            raise Pause('CPP 票页需登录，公告单独监测')
        if k in ('qgm','trip') and ('login' in u.path.lower() or u.hostname=='passport.ctrip.com'):
            raise Pause('公开页面需要登录，库存未知。无需在本程序登录，请在官方 App 核对')
        if 'login' in u.path or u.hostname in ('passport.bilibili.com','passport.ctrip.com'):
            raise Pause(NAMES.get(k,'小芒')+'需要本人登录')
        if k=='xm' and u.hostname=='m.ecom.mgtv.com' and u.path.startswith('/good-detail/'):
            raise Pause('官方链接指向其他商品，暂停下单并核实活动')
        raise Pause('专用标签页已切换，保留原页等待核对')
    def background_page(self,k):
        """Only restore missing observer tabs, never a payment/checkout or an active user's tab."""
        if self.c.info(self.tabs[k]):return
        with self.restore_lock:
            self.check()
            if order.LOCK.exists() or self.held or self.extra.get('checkout'):raise BadRead('监测页未连接，需先检查订单')
            if self.reopened.get(k,0)>time.time():raise BadRead('监测页正在等待恢复')
            self.health()
            old=self.tabs[k]
            if not open_missing(self.c,self.tabs,k,self.check):
                if self.c.info(old):return
                raise BadRead('专用监测页未连接')
            self.reopened[k]=time.time()+300
            if k=='xm':
                self.target=self.tabs[k]
                self.x_old=None
                self.x_refresh=time.time()+daily('xm',True)
            if k=='orders':self.od.orders=self.tabs[k]
            if k=='guideRoute':self.od.viewer=self.tabs[k]
            if k in ('xm','orders','guideRoute'):
                self.od.reference=''
                self.x_ready=0
            log((NAMES.get(k) or '小芒核验页')+' · 已在后台重新打开')
        for i in range(30):
            self.wait(.35)
            u=(self.c.info(self.tabs[k]) or {}).get('url','')
            if u and u!='about:blank':break
        self.ensure(k)
        if self.read(k,'document.hidden && !document.hasFocus()') is not True:
            raise Pause('新页面正在前台使用，暂停刷新')
    def observe(self,target,signal,revision):
        self.db.observe(target,signal,seen_s=int(time.time()),revision=int(revision))
        # Dispatch based on the verified state. Never interpret text as permission to buy.
        return [r for r in self.db.pending(int(time.time())) if r[1]==target.key()]
    def post(self,k,notices,msg):
        for ident,_,_,topic in notices:
            if self.alert(k+'-'+topic,msg):
                self.db.acknowledge(ident)
    def ok(self,k):
        self.fail.pop(k,None)
        self.alerted.pop('fail-'+k,None)
    def restore_b(self,prior):
        gate=prior_b_pause(prior)
        if gate is None:return
        self.state['b_pause']=gate
        self.b_strikes=1
        self.next['b']=max(time.time(),gate['until'])
        self.record('b',self.b_message(gate),'error',increment=False)

    @staticmethod
    def b_message(gate):
        if gate['manual']:
            return '需本人核对。请在专用浏览器原 B 站票页完成验证，手动刷新一次，再切回实时面板。'
        return 'B 站暂时限频，等待至 '+stamp(gate['until'])+' 再复查，库存未知。'

    def read_b(self):
        gate=self.state.get('b_pause')
        if gate and time.time()<gate['until']:return {'local':True,'ready':False}
        try:self.ensure('b')
        except BadRead:
            if gate and gate['manual']:
                raise Pause('未找到原 B 站票页。请在监测程序主窗口点“查看 B 站票页与验证”，核对后切回面板。') from None
            raise
        if gate and gate['manual']:
            return self.read('b',B_LOCAL,timeout=4)
        return self.read('b',BJS,timeout=12)

    def bstep(self,d=None):
        if d is None:d=self.read_b()
        if not isinstance(d,dict):raise BadRead('无法读取票档')
        now=time.time()
        gate=self.state.get('b_pause')
        if gate and (gate['manual'] or now<gate['until']):
            # Do not navigate or send a request while waiting for the user.
            if (now>=gate['until'] and d.get('local') is True and d.get('ready') is True
                    and type(d.get('stamp')) is int and d['stamp']>gate['stamp']):
                self.state.pop('b_pause',None)
                self.b_resume_slow=now+600
                self.next['b']=now
                self.record('b','已检测到新的票页，等待核对两天余票。','attention',increment=False)
                self.ok('b')
            else:
                self.next['b']=max(gate['until'],now+10)
            return
        if d.get('local'):raise BadRead('等待核对 B 站票页')
        if d.get('error')=='busy':raise Pause('购票页正在前台使用，切回后台后恢复')
        manual=d.get('http') in (401,403,412) or d.get('error')=='challenge' or d.get('code') in (-352,-412)
        wait=retry_after(d.get('retry'),now)
        if manual or d.get('http')==429 or d.get('code')==-509 or (wait and (d.get('http') or d.get('error'))):
            self.b_strikes+=1
            delay=max(wait,0 if manual else min(1800,120*2**min(self.b_strikes-1,4)))
            stamp_ms=d.get('stamp')
            if type(stamp_ms) is not int or stamp_ms<=0:stamp_ms=int(now*1000)
            gate={'manual':manual,'stamp':stamp_ms,'until':now+delay}
            self.state['b_pause']=gate
            self.next['b']=max(now+10,gate['until'])
            raise Pause(self.b_message(gate))
        if d.get('http') or d.get('error'):raise BadRead('未取到公开项目状态')
        if self.state.pop('b_pause',None):self.b_resume_slow=now+600
        if now>=self.b_resume_slow:self.b_strikes=0
        # One project response carries two distinct screens. Never let an
        # absent or stale first day obscure a valid second day.
        rev=time.time_ns()//1000000
        results={day:b_status(d,day) for day in DAYS}
        reported={}
        for day,(sig,line,_) in results.items():
            events=self.observe(B_TARGETS[day],sig,rev)
            if sig==Signal.LABEL:
                reported[day]=[x for x in events if x[3]=='check_label']
            if sig==Signal.CLOSED:self.alerted.pop('b-check_label',None)
        fresh=d.get('freshFor',0)
        if type(fresh) not in (int,float) or fresh<0:fresh=0
        if all(result[0]==Signal.UNKNOWN for result in results.values()):
            self.b_unverified+=1
            previous=' · 上次核实为 '+self.b_last if self.b_last else ''
            self.record('b','两天票档待复核'+previous,'attention',increment=False)
            self.next['b']=time.time()+max(3 if self.b_unverified<3 else 30,fresh,10 if now<self.b_resume_slow else 0)
            self.ok('b')
            return
        self.b_unverified=0
        labels={day:(line.split(' · ')[-1] if sig!=Signal.UNKNOWN else '待复核')
                for day,(sig,line,_) in results.items()}
        line='　'.join(f'{day} 日{label}' for day,label in labels.items())
        self.b_last=line
        changes=[f'{day} 日 '+changed for day,(_,_,changed) in results.items() if changed]
        partial=any(row[0]==Signal.UNKNOWN for row in results.values())
        state='positive' if reported else ('attention' if partial or changes else 'ok')
        target_s=max(10 if time.time()<self.b_resume_slow else 0,daily('b'))
        self.record('b',line+' · 普通票 108 元',state,increment=not partial or bool(reported))
        self.state['sources']['b'].update(target_s=target_s,days=labels)
        self.ok('b')
        self.next['b']=max(time.time()+fresh,deadline(self.started.get('b',time.time()),target_s))
        notify=[day for day,events in reported.items() if events]
        if notify:
            detail='、'.join(f'{day} 日{labels[day]}' for day in notify)
            if self.alert('b-check_label','B 站会员购 108 元普通票 '+detail+'。请在哔哩哔哩 App 核对余票。自行购买前请停止小芒自动提交。'):
                for day in notify:
                    for entry in reported[day]:self.db.acknowledge(entry[0])
        if changes:self.alert('change-b','B 站会员购 '+'，'.join(changes),86400)
    def read_other(self,k):
        js=SOURCES+'('+json.dumps(k)+')'
        def snapshot():
            self.ensure(k)
            item=self.read(k,js)
            if not isinstance(item,dict):raise BadRead('无法读取页面')
            if item.get('error') in ('busy','challenge'):
                raise Pause('页面正在使用或需要验证，暂停刷新')
            if type(item.get('stamp')) is not int or item['stamp']<=0:
                raise BadRead('网页缺少加载标识，无法核实是否为新页面')
            return item

        r=snapshot()
        side=k in SIDE_TICKETS
        if side and k not in self.fail:
            # Read the same rendered page locally between network refreshes.
            # A late ticket row is actionable without opening another page.
            if (self.page_stamp.get(k)==r.get('stamp') and
                    time.time()<self.page_due.get(k,0) and r.get('age',0)<daily(k)):
                return r
            # At the refresh boundary, deliver a just-rendered row once before reloading.
            if (r.get('stocks') and r.get('age',0)<daily(k)+2 and k in self.page_stamp
                    and self.page_stamp[k]==r.get('stamp') and r['stocks']!=self.page_rows.get(k)):
                return r
            if r.get('error')=='service' and k not in self.page_stamp and r.get('age',0)<daily(k):return r
        previous=self.state['sources'].get(k,{})
        refresh=(previous.get('count') or r.get('error') or k in self.fail or
                 (side and r.get('age',0)>=daily(k)))
        old=None
        if refresh:
            self.check()
            if not self.c.navigate(self.tabs[k],URL[k]):raise BadRead('未能刷新活动页')
            old=r['stamp']
            self.wait(.6)
            r=snapshot()
        until=time.monotonic()+12
        while True:
            if old is None or r['stamp']>old:
                if r.get('error')=='service':return r
                if not r.get('error'):
                    # The CTA on Ctrip may precede a booking error or real ticket rows.
                    # Never delay a concrete stock reading for the generic button.
                    if not side or r.get('stocks') or r.get('age',99)>=(6 if k=='trip' else 2):
                        return r
            if time.monotonic()>=until:raise BadRead('未识别页面更新，未推断余票')
            self.wait(.6)
            r=snapshot()

    def other(self,k,r=None):
        if k in ('returns','wechat','release'):
            if r is None:r=self.read_public(k)
            if k=='release':
                self.state['update_version']=r['version']
            elif k=='returns':
                # Announcements, including mentions of returns, never enter stock logic.
                link=organizer_feed.link(r['ident'])
                self.record(k,r['published']+' · '+r['summary'],'limited',link)
            elif r.get('verified') is True:
                self.record(k,'电脑页已核对展期和微信扫码入口 · 需在小程序查票','limited',trip_portal.URL)
            else:raise BadRead('暂时无法核实携程微信入口')
            self.ok(k)
            self.next[k]=time.time()+daily(k)
            return
        if k=='organizer':
            # This fixed public announcement never constitutes evidence of inventory.
            if r is None:r=self.read_bulletin()
            if r.get('verified') is True:
                self.record(k,'第二波预约 · 12 月 23 日 18:00，公告已核对','ok',bulletin.URL)
            elif r.get('verified') is False:
                self.record(k,'公告内容已变化，请打开主办方原文核对','attention',bulletin.URL)
            else:raise BadRead('未能核实主办方公告，请查看原文')
            self.state['sources'][k]['verified']=r['verified']
            self.ok(k)
            self.next[k]=time.time()+daily(k)
            return
        if r is None:r=self.read_other(k)
        if r.get('error')=='service':
            if k=='trip' and r.get('scheduleVerified') is True:
                raise BadRead('已核对 CP33 展期，票档加载失败 · 可从携程电脑页扫码核对')
            raise BadRead('页面提示系统繁忙或加载失败 · 库存未知，请在官方 App 核对')
        if r.get('error'):raise BadRead('页面尚未就绪，库存未知')
        rows=r.get('stocks',[r.get('stock')])
        rows=[row for row in rows if isinstance(row,dict)] if isinstance(rows,list) else []
        available={}
        days={str(day):'未知' for day in DAYS}
        for day in DAYS:
            entries=[row for row in rows if row.get('date')==f'2026-12-{day}']
            if len(entries)!=1:continue
            item={'stock':entries[0]}
            if positive_stock(k,item):
                available[day]=days[str(day)]=entries[0]['status']
            elif positive_stock(k,item,closed=True):
                days[str(day)]='已售罄'
                self.stock_seen.discard((k,day))
                self.alerted.pop('stock-'+k,None)
        scoped=k in SIDE_TICKETS
        verified=scoped and any(v!='未知' for v in days.values())
        if verified:
            msg='　'.join(f'{day} 日{label}' for day,label in days.items())+' · 普通票 108 元'
            news,link='',URL[k]
        else:msg,news,link=channel(k,r)
        doc=r.get('stamp')
        fresh=not scoped or doc is None or self.page_stamp.get(k)!=doc
        level='positive' if available else 'attention' if news else 'limited' if scoped and not verified else 'ok'
        self.record(k,msg,level,link,increment=fresh)
        self.ok(k)
        now=time.time()
        period=daily(k)
        if scoped:
            self.page_rows[k]=rows
            if fresh:
                self.page_stamp[k]=doc
                self.page_due[k]=deadline(self.started.get(k,now),period)
            if verified and (doc is None or self.verified_stamp.get(k)!=doc):
                self.verified_stamp[k]=doc
                self.verified_pages[k]=self.verified_pages.get(k,0)+1
            self.state['sources'][k].update(days=days,stock_pages=self.verified_pages.get(k,0))
            self.next[k]=min(self.page_due[k],now+LOCAL_CHECK_S)
        else:self.next[k]=deadline(self.started.get(k,now),period)
        new_days=[day for day in available if (k,day) not in self.stock_seen]
        if new_days:
            # Only name genuinely available dates in the popup. The full panel also shows closed days.
            detail='、'.join(f'{day} 日{available[day]}' for day in new_days)
            if self.alert('stock-'+k,NAMES[k]+' '+detail+' · 普通票 108 元。请打开官方平台核对，自行购买前先停止小芒自动提交。'):
                self.stock_seen.update((k,day) for day in new_days)
        if news:self.alert('change-'+k,NAMES[k]+' · '+news,86400*8)

    def ordercheck(self,refresh=True):
        self.ensure('orders')
        self.od.orders=self.tabs['orders']
        if not refresh and self.read('orders',IDLE) is not True:raise Pause('订单页在前台，请切回实时面板')
        try:
            result=self.od.refresh(self.od.orders,'empty') if refresh else self.od.js(self.od.orders,'empty',wait=5)
        except order.LoginExpired as e:raise LoginRequired(str(e)) from None
        except order.CheckFailed as e:
            self.ensure('orders')
            raise Pause(str(e)) from None
        except order.StopOrder:
            self.ensure('orders')
            raise BadRead('订单列表暂时无法刷新')
        self.ensure('orders')
        self.x_orders=0
        if result=='empty':
            self.x_orders=time.time()
            self.state['orders']=stamp()+' · 全部订单为空'
        elif result in ('existing','otherOrder'):
            if result=='existing' and self.od.js(self.od.orders,'receipt',wait=1)=='pending':
                self.follow_order('pending')
                return
            self.state['orders']='订单列表非空，已禁止自动提交。请先核对小芒订单。'
            self.held=True
            self.hold_reason='订单非空，核实后才能继续'
            self.alert('orders-used','小芒订单列表非空，已禁止自动提交，请查看小芒。')
        elif result=='login':raise LoginRequired('小芒需要登录，请在专用浏览器完成')
        elif result=='blocked':raise Pause('订单页有弹窗或验证，请处理后切回实时面板。')
        else:raise BadRead('订单状态待核验')
        self.next['orders']=time.time()+daily('orders')
        self.ok('orders')
        log('核验 '+self.state['orders'])
    def xread(self,old=None):
        deadline=time.monotonic()+12
        preset_wait=None
        while True:
            self.ensure('xm')
            r=self.read('xm',XJS)
            if valid_label(r) and r['stamp']!=old and r.get('limited'):
                self.next['xm']=float('inf')
                raise Pause('小芒提示访问限制，已停止该来源的自动请求')
            if valid_label(r) and r['stamp']!=old and r.get('http',0)>=500:
                raise BadRead('小芒页面暂时无法访问')
            if valid_label(r) and r['stamp']!=old and r['state']!='loading':
                if not r.get('hidden'):raise Pause('商品页在前台，切到后台后恢复')
                if r['state'] in ('blocked','obstructed'):
                    if old is not None and r.get('age',99)<3 and time.monotonic()<deadline:
                        self.wait(.25)
                        continue
                    raise Pause('小芒按钮被遮挡，库存未知。请查看商品页，完成验证后切回面板')
                if r['state']=='login':raise LoginRequired('小芒需要重新登录')
                # The footer can render before the preset badge on a restored session.
                # Only re-read this document. Never fill a missing badge from cache.
                if (self.submit and not self.held and r['stamp']!=self.x_old and
                        r['state'] in ('no_store','entry','possible','ended','notice') and
                        r.get('kind')!='delisted' and r.get('preset') is not True):
                    now=time.monotonic()
                    if preset_wait is None:preset_wait=min(deadline,now+1.6)
                    if now<preset_wait:
                        self.wait(min(.2,preset_wait-now))
                        continue
                return r
            if time.monotonic()>deadline:raise BadRead('小芒新页面未就绪')
            self.wait(.2)

    def xmload(self,d,via=False):
        if not d['hidden'] or not d['idle']:raise Pause('页面正在使用，未刷新')
        self.check()
        if not self.c.navigate(self.target,SHORT if via else URL['xm']):raise BadRead('加载商品页失败')
        if via:
            self.x_link=time.time()+900
            for _ in range(12):
                if not (self.c.info(self.target) or {}).get('url','').startswith(SHORT):break
                self.wait(.4)
        r=self.xread(d['stamp'])
        # The disabled button sometimes renders before the delisted banner.
        if r['age']<2 and r.get('kind')=='disabled':
            for _ in range(7):
                self.wait(.2)
                r=self.xread(d['stamp'])
                if r.get('kind')!='disabled':break
        if via:log('小芒官方短链仍指向已核实商品')
        return r

    def prepare(self,d):
        if self.held:return self.hold_reason+' · 仅监测'
        if not self.submit:return '仅监测 · 当前不会提交订单'
        if order.LOCK.exists():
            self.held=True
            self.hold_reason='已有一次提交记录'
            return self.hold_reason+' · 请先查单'
        if d.get('kind')=='delisted':
            self.od.reference=''
            self.x_ready=0
            return '小芒已下架，重新上架后核验预选人，哪天可买就选哪天'
        if self.check_problem and self.x_ready<0 and time.time() < -self.x_ready:
            return self.check_problem
        if d.get('preset') is not True:
            self.x_ready=min(self.x_ready,0)
            self.od.reference=''
            return '商品页未显示“已设置”。请确认预选已保存，再切回实时面板复查。'
        if not self.x_orders or time.time()-self.x_orders>2100:
            return '订单列表待刷新，暂不能提交'
        if not self.od.reference or time.time()-self.x_ready>=1800:
            self.background_page('guideRoute')
            self.ensure('guideRoute')
            self.ensure('orders')
            try:
                self.od.reference=''
                # The wizard may have opened a missing observer tab since startup.
                self.od.viewer,self.od.orders=self.tabs['guideRoute'],self.tabs['orders']
                self.od.precheck()
                self.check_problem=''
                self.x_ready=self.x_orders=time.time()
                self.next['orders']=time.time()+1800
                self.state['orders']=stamp()+' · 预选人已核实，全部订单为空'
            except order.LoginExpired as e:
                raise LoginRequired(str(e)) from None
            except (order.ViewerChanged,order.ExistingOrder) as e:
                self.held=True
                self.hold_reason=str(e)
                self.x_ready=0
                self.od.reference=''
                self.submit=False
                self.next['orders']=float('inf')
                self.state['orders']=self.hold_reason
                log(self.hold_reason)
                return self.hold_reason
            except order.StopOrder as e:
                self.od.reference=''
                self.x_ready=-(time.time()+60)
                self.ensure('guideRoute')
                self.ensure('orders')
                # Keep only fixed local explanations, including throughout the cooldown.
                self.check_problem=str(e) if isinstance(e,order.CheckFailed) else '请核对预选和订单后复查。'
                if isinstance(e,order.CheckFailed) and e.page=='订单页':
                    self.x_orders=0
                    self.state['orders']=self.check_problem
                    if self.next['orders']!=float('inf'):self.next['orders']=time.time()+60
                log('小芒核验暂停 · '+self.check_problem)
                return self.check_problem
        if not self.enabled():return '核验通过 · 请回到向导确认是否启用自动提交'
        return '小芒已就绪 · 任一天可买就提交 1 张，付款由你完成'

    def acquire(self,d):
        # Only the dedicated Xiaomang product can reach this path.
        if (not self.enabled() or self.held or order.LOCK.exists() or not eligible(d)
            or d.get('age',0)>=XM_ENTRY_MAX_AGE or self.extra.get('reopen')==d['stamp']
            or not order.valid_ref(self.od.reference) or not self.x_orders or
            time.time()-self.x_orders>2100 or self.x_ready<=0 or time.time()-self.x_ready>=1800):
            return False
        self.check()
        self.health()
        self.ensure('orders')
        self.ensure('guideRoute')
        new=self.xread()
        if not eligible(new) or d['stamp']!=new['stamp'] or new.get('age',0)>=XM_ENTRY_MAX_AGE:return False
        self.state['automatic']='核对两天的可选场次、数量、总价与观演人。请勿同时提交。'
        self.save()
        self.check()
        self.held=True
        self.hold_reason='购票流程已开始，等待确认'
        self.extra['checkout']=True
        self.extra['opened_stamp']=new['stamp']
        self.advance_checkout(start=True)
        return True

    def checkout_progress(self,stage):
        self.state['checkout']=stage
        self.state['automatic']={
            'sku':'已打开购买入口，正在核对 26 日和 27 日普通票',
            'review':'正在核对'+(f' {self.od.day} 日' if self.od.day else '')+'订单、观演人、1 张票及合计 108 元',
            'submitted':'已点提交，正在查单。请勿再次提交。',
            'uncertain':'未收到点击回执，正在查单。请勿再次提交。',
            'cashier':'已出现收款或下单提示，请查看小芒。正在核实待付款订单。',
            'rejected':'页面提示缺票或提交失败，正在查单。不会重复提交。'
        }[stage]
        if stage in ('submitted','uncertain','cashier','rejected'):
            self.state['orders']='等待小芒订单列表确认'
        self.save()
        if stage=='cashier':
            self.cashier=True
            self.alert('cashier','小芒出现收款或下单提示。订单列表仍在核对，请勿重复提交。',86400)

    def advance_checkout(self,start=False):
        self.check()
        self.next['xm']=float('inf')
        try:
            if not start:self.health()
            outcome=self.od.attempt(self.target) if start else self.od.advance(self.target)
        except Done:raise
        except Exception as e:
            self.continuing=False
            if order.LOCK.exists():
                self.follow_order('uncertain')
                return
            why=str(e) if isinstance(e,order.StopOrder) else '流程异常，请检查原购票页。'
            self.hold_reason=why
            self.state.update(checkout='review-needed',automatic='小芒需要本人核对 · '+why)
            self.alert('xstop','小芒 '+why+' 已保留原页面，未自动提交。')
            return
        self.continuing=outcome=='waiting'
        if self.continuing:
            self.next['xm']=time.time()+.25
            return
        if order.LOCK.exists() or outcome=='pending':
            self.follow_order(outcome)
            return
        if outcome in ('noDay','gone','obstructed','stockRejected'):
            if outcome=='stockRejected':
                self.x_stock_wait=min(300,max(30,2*self.x_stock_wait))
                self.x_ready=0
            text={'noDay':'两天均未找到可选票档','gone':'购买入口已变化，等待新页面',
                  'stockRejected':f'商品库存不足，{self.x_stock_wait} 秒后重新监测',
                  'obstructed':'购买按钮被遮挡，库存未知'}[outcome]
            self.state.update(checkout='',automatic=text+'，未提交')
            self.record('xm',text,'ok' if outcome=='noDay' else 'attention',increment=False)
            self.held=False
            self.hold_reason=''
            self.extra.pop('checkout',None)
            wait={'noDay':3,'stockRejected':self.x_stock_wait}.get(outcome,10)
            self.x_entry=time.time()+max(wait,daily('xm'))
            self.x_refresh=self.x_entry
            self.next['xm']=self.x_entry
            self.extra['reopen']=self.extra.pop('opened_stamp')
            return
        self.state['automatic']='未知购票状态，保留原页，请本人核对'
        self.alert('xstop',self.state['automatic'])

    def follow_order(self,result=None):
        """Do not navigate the product/cashier tab. Only the separate order list may refresh."""
        self.held=self.tracking=True
        self.continuing=False
        self.extra['checkout']=True
        self.hold_reason='正在核对小芒订单，禁止重复提交'
        self.next={k:float('inf') for k in self.next}
        self.x_refresh=0
        self.receipt_at=time.time()
        self.state.update(checkout='checking',automatic='正在核对小芒订单，禁止重复提交',
                          orders='待查单，尚未确认有票')
        if result is not None:self.receipt_result(result)
        else:
            self.next['orders']=self.receipt_at
            self.save()

    def receipt_result(self,result):
        self.receipt_checks+=1
        day=self.od.day
        if result in ('pending','paid','closed') and day not in DAYS:result='uncertain'
        delay=(2,5,10,20,30,60)[min(self.receipt_checks-1,5)]
        if result=='pending':
            delay=15
            if not self.confirmed:
                self.confirmed='pending'
                self.record('xm',f'已核实待付款 · {day} 日 108 元 × 1','positive',URL['orders'],increment=False)
            self.state.update(checkout='pending',orders=stamp()+f' · 已核实 {day} 日 108 元 1 张待付款订单',
                              automatic='请立即在小芒核对订单并付款。后台只查单，不会付款。')
            if 'pending' not in self.alerted:
                self.alert('pending',f'已在小芒订单列表核实 CP33 12 月 {day} 日 108 元 1 张待付款。请立即打开小芒订单，核对后自行付款，留意页面倒计时。',86400)
        elif result in ('paid','closed'):
            self.confirmed=result
            status='已付款' if result=='paid' else '订单已取消、关闭或过期'
            self.state.update(checkout=result,orders=stamp()+' · '+status,automatic='小芒显示'+status+'，不会重复提交。')
            self.record('xm',status,'ok',URL['orders'],increment=False)
            self.end_now=True
        else:
            label={'login':'需登录小芒','blocked':'平台要求验证或限制访问','busy':'订单页正在使用',
                   'existing':'有订单，尚不能确认票种、数量或状态','empty':'列表暂未显示订单',
                   'otherOrder':'未见匹配订单'}.get(result,'订单状态暂时无法确认')
            if self.confirmed=='pending':label+='，请复核此前的待付款订单'
            self.state.update(checkout='checking',orders=stamp()+' · '+label,
                 automatic='已保留原页，正在查单。请勿重复提交。')
            if result in ('login','blocked','busy'):delay=30
            if (not self.cashier and self.receipt_checks==1) or result in ('login','blocked') or (
                    self.receipt_checks>=3 and not self.confirmed and 'verify-order' not in self.alerted):
                self.alert('verify-order','小芒'+label+'。请立即打开订单核对，后台会继续查单，不会重复提交或付款。',1800)
        self.receipt_at=time.time()+delay
        self.next['orders']=self.receipt_at
        self.save()

    def poll_receipt(self):
        self.check()
        result='uncertain'
        try:
            self.health()
            if not self.cashier and not self.confirmed and self.receipt_checks<6 and order.LOCK.exists():
                if self.od.js(self.target,'outcome')=='paymentPage':self.checkout_progress('cashier')
            self.od.orders=self.tabs['orders']
            if not self.c.info(self.od.orders):
                if self.reopened.get('orders',0)>time.time():raise BadRead()
                if not open_missing(self.c,self.tabs,'orders',self.check):raise BadRead()
                self.od.orders=self.tabs['orders']
                self.reopened['orders']=time.time()+90
                self.wait(.6)
            # Never refresh a page in use or one that asks for verification.
            if order.at(self.od.page(self.od.orders),'/login'):result='login'
            elif order.at(self.od.page(self.od.orders),'/order-list'):
                current=self.od.js(self.od.orders,'receipt')
                if current in ('login','blocked'):result=current
                elif self.read('orders',IDLE) is not True:result='busy'
                else:result=self.od.refresh(self.od.orders,'receipt')
        except Done:raise
        except Exception as exc:
            log('查单暂不可用 '+type(exc).__name__)
        self.receipt_result(result)

    def read_xm(self):
        d=self.xread()
        old=self.extra.get('reopen')
        if old is not None and d['stamp']!=old:
            self.extra.pop('reopen',None)
            old=None
        if order.LOCK.exists() or self.tracking or self.extra.get('checkout'):return d
        if d.get('kind')=='stockNotice':return d
        if old is not None and d['state']=='panel' and d.get('day')=='unavailable':
            if d.get('kind')=='stockRejected' and time.time()<self.x_entry:return d
            if self.read('xm',IDLE.replace(',.van-popup--bottom','')) is not True:
                raise Pause('当前选票页正在使用')
            r=self.xread()
            if (r['stamp']!=old or r['state']!='panel' or r.get('day')!='unavailable' or
                    r.get('kind')!=d.get('kind') or order.LOCK.exists()):return r
            d=self.xmload({**r,'idle':True})
            self.extra.pop('reopen',None)
            return d
        # A disappearing or obstructed button must not cause repeated attempts
        # on one stale document. Read-only mode must also renew an idle entry.
        entry=d['state'] in ('entry','possible','ended')
        due=time.time()>=self.x_refresh
        renew=entry and (old is not None or d.get('age',0)>=XM_ENTRY_MAX_AGE or
                         (due and self.x_old==d['stamp'] and
                          (not self.enabled() or not eligible(d) or not self.od.reference)))
        if ((due and d['state']=='no_store') or renew) and d.get('idle'):
            r=self.xread()
            if r['stamp']==d['stamp'] and r['state']==d['state'] and r.get('idle'):
                via=r.get('kind')=='delisted' and time.time()>=self.x_link
                d=self.xmload(r,via)
                self.extra.pop('reopen',None)
            else:d=r
        return d

    def notice(self,d):
        fresh=self.x_old!=d['stamp']
        self.x_old=d['stamp']
        self.x_refresh=0
        self.next['xm']=time.time()+2
        self.record('xm','实名制观演提示待确认，库存未知','attention',increment=fresh)
        self.ok('xm')
        self.state['automatic']=self.prepare(d)
        if not self.enabled() or self.setup_step()!='ready':
            if not self.submit:self.state['automatic']='仅监测 · 请在小芒查看实名制观演提示后切回面板'
            return
        if self.extra.get('acknowledged')==d['stamp']:
            raise Pause('实名制观演提示仍在，请本人查看小芒后切回面板')
        self.check()
        if type(d['stamp']) is not int or order.LOCK.exists() or self.held:return
        self.ensure('xm')
        self.extra['acknowledged']=d['stamp']
        result=self.read('xm',ACK_NOTICE.replace('__CP33_STAMP__',str(d['stamp'])))
        if not isinstance(result,dict) or result.get('state')!='acknowledged':
            raise Pause('实名提示发生变化，请本人核对小芒，未发起购买')
        self.state['automatic']='已关闭实名说明，等待核对购票入口'
        log('已核实固定实名说明并点过一次“知道了”，尚未购买')
        self.next['xm']=time.time()+.6
    def xmstep(self,d=None):
        if self.held and self.extra.get('checkout'):
            self.next['xm']=float('inf')
            return
        if d is None:d=self.read_xm()
        self.x_review_blocked=False
        if d['state']=='panel' and d.get('kind')=='stockNotice':
            self.x_review_blocked=True
            self.next['xm']=time.time()+15
            self.record('xm','原选票页提示商品库存不足，其他场次库存未知','attention',increment=False)
            self.state['automatic']='已保留选票页，请本人核对。程序未提交订单。'
            # Never attach the checkout flow to a replacement picker. Only a
            # read-only session can use one separate background observer.
            if (not self.submit and not self.held and not self.tracking and not order.LOCK.exists()
                    and d.get('hidden') is True and not self.extra.get('separate_observer')):
                self.check()
                self.health()
                self.ensure('xm')
                self.extra['separate_observer']=True
                observer=self.c.new_tab(URL['xm'],background=True)
                if observer and observer!=self.target:
                    self.tabs['xm']=self.target=observer
                    self.x_old=None
                    self.next['xm']=time.time()+1
                    self.state['automatic']='已保留原选票页，在另一个后台标签页只读监测'
                    log(self.state['automatic'])
            return
        if d['state']=='notice':
            self.notice(d)
            return
        if self.x_old!=d['stamp']:
            # Count the page load towards the period, without overlapping or catching up.
            self.x_refresh=deadline(self.started.get('xm',time.time()),daily('xm',d.get('kind')=='delisted'))
        sig=xiaomang(d)
        day=d.get('date')
        if sig==Signal.SELECTED and day not in DAYS:sig=Signal.UNKNOWN
        notices=self.observe(XM_TARGETS.get(day,XM),sig,d['stamp'])
        if sig in (Signal.CLOSED,Signal.DISABLED,Signal.DELISTED,Signal.RESTOCKING):
            self.observe(XM_TARGETS[27],sig,d['stamp'])
            self.alerted.pop('xm-candidate',None)
        line=XTEXT.get(sig.value,'页面需核对')
        if sig==Signal.SELECTED:line=f'{day} 日普通票 108 元 · '+line
        if sig==Signal.SCHEDULE and d.get('notice'):line+=' · '+d['notice']
        self.record('xm',line,'attention' if sig in (Signal.UNKNOWN,Signal.SCHEDULE,Signal.ENTRY,Signal.SELECTED) else 'ok',
                    increment=self.x_old!=d['stamp'])
        self.x_old=d['stamp']
        self.ok('xm')
        self.next['xm']=time.time()+(.4 if d['state']=='no_store' else 1)
        if self.x_refresh>time.time():self.next['xm']=min(self.next['xm'],self.x_refresh)
        if sig==Signal.UNKNOWN:
            self.x_review_blocked=True
            self.state['automatic']='小芒页面变化，不能提交'
            self.alert('change-xm','小芒页面出现未识别变化，请在专用浏览器核对。')
            return
        if d['state']=='panel' or not d['idle']:
            self.x_review_blocked=True
            self.state['automatic']='选票页已打开，等待本人核对'
            self.post('xm',notices,'小芒 '+line+'，尚未下单，请核对。')
            return
        self.state['automatic']=self.prepare(d)
        if sig==Signal.DELISTED:
            self.alerted.pop('preset',None)
        elif self.submit and not self.held and (not d.get('preset') or not self.od.reference):
            self.alert('preset','小芒已不再显示下架。'+self.state['automatic']+'，请在商品页核实实名预选。',1800)
        if d['state']=='entry' and time.time()>=self.x_entry:
            if self.acquire(d):
                if self.held:self.extra['checkout']=True
                return
        if notices:self.post('xm',notices,'小芒 '+line+'。'+self.state['automatic'])

    def issue(self,k,why,paused=False):
        if k in ('xm','orders') and isinstance(why,LoginRequired) and self.submit and not self.held:
            # Check the account again after sign-in, without rebinding the authorized viewer.
            self.x_orders=self.x_ready=0
            self.od.reference=''
            self.state['orders']=str(why)
            if k=='xm' and self.next['orders']!=float('inf'):
                self.next['orders']=min(self.next['orders'],time.time()+25)
        why=str(why)
        n=self.fail[k]=self.fail.get(k,0)+1
        if self.next[k]!=float('inf'):
            delay=25 if paused else min(600,max(30,daily(k))*(2**min(n-1,4)))
            # Cold start can finish before the order list renders. Re-read the same
            # hidden page once, without a navigation or a submission retry.
            if (k=='orders' and n==1 and not paused and why=='订单状态待核验'
                    and self.reopened.get('orders',0)>time.time()+15):
                delay=5
            self.next[k]=time.time()+delay
            if k=='b' and self.state.get('b_pause'):
                gate=self.state['b_pause']
                self.next[k]=max(gate['until'],time.time()+10 if gate['manual'] else self.next[k])
        if k in PUBLIC_PAGES:
            self.next[k]=time.time()+daily(k)
            if k=='release':return
            msg,url={'organizer':('本次未核实公告，点此查看原文',bulletin.URL),
                     'returns':('暂未读到最新回流说明，请查看主办方原文',organizer_feed.URL),
                     'wechat':('微信入口待核对，可打开携程电脑页查看',trip_portal.URL)}[k]
            self.record(k,msg,'attention',url,increment=False)
            return
        if k=='orders':
            self.x_orders=0
            if why=='订单状态待核验':why='订单页尚未显示“全部”或“没有相关订单”。请在小芒核对后切回实时面板。'
            self.state['orders']=why
            self.state['automatic']='小芒订单核验中断，暂不能提交'
        else:
            self.record(k,why,'error',increment=False)
        if k=='b':
            for target in B_TARGETS.values():self.observe(target,Signal.UNKNOWN,time.time_ns()//1000000)
        if k=='xm':self.state['automatic']='小芒操作暂停 · '+why
        if ('前台' not in why and '正在使用' not in why) and (paused or n>=3):
            self.alert('fail-'+k,NAMES.get(k,'小芒')+' · '+why+'。请检查 CP33 专用浏览器。',1800)
    def cycle(self,k):
        self.check()
        self.health()
        if k=='orders':self.ordercheck()
        elif k=='b':self.bstep()
        elif k=='xm':self.xmstep()
        else:self.other(k)

    def read_bulletin(self):
        try:return bulletin.read()
        except (ValueError,OSError):raise BadRead('未能读取主办方公告') from None

    def read_public(self,k):
        try:
            return {'returns':organizer_feed,'wechat':trip_portal,'release':release_check}[k].read()
        except (ValueError,OSError):raise BadRead('公开页面暂时无法核对') from None

    def pull(self,k):
        # Only independent observation pages run concurrently. One in-flight read per source.
        self.check()
        self.health()
        if k=='b':r=self.read_b()
        elif k=='xm':r=self.read_xm()
        elif k=='organizer':r=self.read_bulletin()
        elif k in PUBLIC_PAGES:r=self.read_public(k)
        else:r=self.read_other(k)
        if not isinstance(r,dict):raise BadRead('未读取到有效页面')
        return r

    def schedule(self,k):
        """Commit results, update SQLite, check orders and perform any checkout only on this thread."""
        if self.tracking:return False
        if self.continuing:
            if k=='xm':
                self.advance_checkout()
                return True
            if k=='orders':return False
        if k in self.jobs:
            if not self.jobs[k].done():return False
            r=self.jobs.pop(k).result()
            self.check()
            if k=='b':self.bstep(r)
            elif k=='xm':self.xmstep(r)
            else:self.other(k,r)
            return True
        if k=='xm' and self.held and self.extra.get('checkout'):
            self.next[k]=float('inf')
            return True
        if k=='b' and self.state.get('b_pause'):
            gate=self.state['b_pause']
            if not gate['manual'] and time.time()>=gate['until']:
                self.background_page('b')
        elif k not in PUBLIC_PAGES and (k=='orders' or k in self.fail):
            self.background_page(k)
        if k=='orders':
            self.health()
            self.ordercheck(refresh=not self.reopened.get('orders',0)>time.time())
            return True
        self.started[k]=time.time()
        self.jobs[k]=self.pool.submit(self.pull,k)
        return False

    def recheck_setup(self):
        if not self.submit or self.held or self.tracking or self.continuing:return
        # An explicit viewer review needs a fresh check, even if the last one is recent.
        # Keep session_viewer pinned. The final approval only wakes the normal poll.
        if not self.enabled():
            self.x_ready=0
            self.od.reference=''
            self.state['setup_rechecks']=self.state.get('setup_rechecks',0)+1
            self.check_problem=''
            self.state['automatic']='正在重新核对预选人和订单'
        if not self.x_orders and self.next['orders']!=float('inf'):
            self.next['orders']=time.time()
        if self.next['xm']!=float('inf'):
            self.next['xm']=time.time()
            if self.x_ready<0:self.x_ready=0
        self.save()

    def run(self):
        mode='允许小芒单次待付款提交' if self.enabled() else '等待向导确认' if self.submit else '只读'
        log('开始 PID '+str(os.getpid())+'，'+mode+'，最晚至 12 月 25 日 23:59:59')
        self.pool=ThreadPoolExecutor(max_workers=6,thread_name_prefix='cp33-read')
        try:
            self.state['phase']='监测中'
            if order.LOCK.exists():
                log('检测到已有提交记录，只恢复查单')
                self.follow_order()
            self.save()
            if not self.submit and not self.tracking:
                self.next['orders']=float('inf')
                self.state['orders']='仅监测，不读取个人订单'
            # Open the guide from prepare() only after the order-list login succeeds.
            for k in ('orders','xm','b','feed','qgm','trip','cpp'):
                if not self.submit and k=='orders':continue
                if k=='b' and self.state.get('b_pause'):continue
                if self.tracking:break
                self.check()
                try:self.background_page(k)
                except (BadRead,Pause) as e:self.issue(k,e,isinstance(e,Pause))
            self.save()
            last_save=time.time()
            while True:
                self.check()
                if order.LOCK.exists() and not self.tracking:self.follow_order()
                if self.recheck is not None and self.recheck.is_set():
                    self.recheck.clear()
                    self.recheck_setup()
                if self.tracking:
                    if time.time()>=self.receipt_at:
                        self.poll_receipt()
                        last_save=time.time()
                    elif time.time()-last_save>=4:
                        self.save()
                        last_save=time.time()
                    self.wait(min(1,max(.05,self.receipt_at-time.time())))
                    continue
                for k in sorted(self.next,key=self.next.get):
                    if self.tracking or order.LOCK.exists():break
                    if k not in self.jobs and time.time()<self.next[k]:continue
                    self.check()
                    self.local_dirty=False
                    try:
                        if not self.schedule(k):continue
                    except Pause as e:self.issue(k,e,True)
                    except BadRead as e:self.issue(k,str(e))
                    except Done:raise
                    except Exception as e:
                        if order.LOCK.exists():
                            self.follow_order('uncertain')
                        elif k=='xm' and self.held:
                            self.state['automatic']='下单流程中断，请先查单，禁止重复提交'
                            self.state['orders']='订单状态未确认'
                            self.alert('exception','小芒下单流程异常，请立即查看小芒订单。已停止自动提交。')
                            self.next['xm']=float('inf')
                        else:self.issue(k,'页面读取中断。请检查专用浏览器有无弹窗，再切回实时面板。错误类型 '+type(e).__name__)
                    if self.end_now:raise Done()
                    if self.tracking or order.LOCK.exists():break
                    if k!='xm' or self.local_dirty or self.fail.get(k) or self.held or time.time()-last_save>4:
                        self.save()
                        last_save=time.time()
                if time.time()-last_save>5:
                    self.save()
                    last_save=time.time()
                self.wait(.10 if self.jobs else min(.3,max(.03,min(self.next.values())-time.time())))
        except Done:
            if self.confirmed in ('paid','closed'):
                self.state['phase']='查单完成'
            elif self.tracking or order.LOCK.exists():
                self.state['phase']='已停止 · 需要查单'
                self.state['automatic']='请及时查看小芒订单，自动查单已结束。'
            else:
                self.state['phase']='已停止'
                self.state['automatic']='监测及自动提交均已停止'
            self.save()
            log(self.state['phase'])
            self.pool.shutdown(wait=True,cancel_futures=True)
            if not order.LOCK.exists() and not self.held:self.cleanup()
        finally:
            self.pool.shutdown(wait=True,cancel_futures=True)
            self.db.close()
            if isinstance(self.c,Browser):self.c.dispose()

    def cleanup(self):
        # Only hidden tabs owned by this run, excluding login, active pages or checkout.
        try:self.health()
        except Exception:return
        closed=set()
        for k,t in self.tabs.items():
            if k=='b' and self.state.get('b_pause'):continue
            try:
                self.ensure(k)
                if self.c.evaluate(t,IDLE,timeout=3) is not True:continue
                if k=='xm':
                    d=self.c.evaluate(t,XJS,timeout=3) or {}
                    if d.get('state')!='no_store' or not d.get('idle'):continue
                if self.c.close_tab(t):closed.add(t)
            except Exception:continue
        active={d.get('targetId') for d in self.c.targets()}
        log('确认已关闭本次闲置页 '+str(len(closed-active)))
