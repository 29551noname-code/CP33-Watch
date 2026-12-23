"""Operate only an app-owned Chromium profile. No external browser service."""
import json, os, re, time, subprocess, threading
from concurrent.futures import Future
from pathlib import Path
from urllib.parse import urlsplit
import websocket
from rules import URL, SHORT
from paths import STATE
from report import write
from desktop import MAC,browser_startup

IDLE_BEFORE_RELOAD="""document.hidden && !document.hasFocus() &&
 !document.querySelector('textarea:focus,input:focus,select:focus,[contenteditable=true]:focus,.van-dialog,[role=alertdialog],iframe[src*=captcha]')"""

class BrowserError(RuntimeError):
    pass

def installed():
    """Resolve vendor executables from the standard install roots."""
    result={}
    if MAC:
        for name,app in [('edge','Microsoft Edge'),('chrome','Google Chrome')]:
            for root in (Path('/Applications'),Path.home()/'Applications'):
                exe=root/(app+'.app')/'Contents'/'MacOS'/app
                if exe.is_file():
                    result[name]=exe
                    break
        return result
    for name,rel in [('edge','Microsoft/Edge/Application/msedge.exe'),
                     ('chrome','Google/Chrome/Application/chrome.exe')]:
        for var in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
            if not os.environ.get(var):continue
            exe=Path(os.environ[var])/rel
            if exe.is_file():
                result[name]=exe
                break
    return result

def choose(kind='auto'):
    candidates=installed()
    if kind=='auto':
        preferred=STATE/'browser.txt'
        last=preferred.read_text(encoding='ascii',errors='ignore').strip() if preferred.is_file() else ''
        kind=last if last in candidates else next(iter(candidates),None)
    if kind not in candidates:raise BrowserError('未找到所选浏览器，请安装桌面版 Edge 或 Chrome。')
    return kind,candidates[kind]

class Pipe:
    """Multiplex local commands and discard unsolicited events. Never log page contents."""
    def __init__(self, endpoint):
        self.socket=websocket.create_connection(endpoint,timeout=3,enable_multithread=True,
                      suppress_origin=True,http_no_proxy=['127.0.0.1','localhost'])
        self.socket.settimeout(None)
        self.pending={}
        self.lock=threading.Lock()
        self.seq=0
        self.alive=True
        threading.Thread(target=self.receive,name='local-browser',daemon=True).start()

    def receive(self):
        try:
            while self.alive:
                raw=self.socket.recv()
                if not raw:break
                reply=json.loads(raw)
                with self.lock:future=self.pending.pop(reply.get('id'),None)
                if future:future.set_result(reply.get('result'))
        except (OSError,ValueError,websocket.WebSocketException):pass
        finally:
            self.alive=False
            with self.lock:
                for f in self.pending.values():f.set_result(None)
                self.pending.clear()

    def call(self, method, params=None, session=None, timeout=5):
        with self.lock:
            if not self.alive:return None
            self.seq+=1
            n=self.seq
            future=self.pending[n]=Future()
        msg={'id':n,'method':method,'params':params or {}}
        if session:msg['sessionId']=session
        try:
            self.socket.send(json.dumps(msg,ensure_ascii=False))
            return future.result(timeout)
        except (TimeoutError,OSError,websocket.WebSocketException):return None
        finally:
            with self.lock:self.pending.pop(n,None)

    def close(self):
        self.alive=False
        try:self.socket.close(timeout=1)
        except Exception:pass

def connect_profile(profile):
    # Chromium chooses a free loopback port. Only use this dedicated directory,
    # never a normal browser profile, arbitrary endpoints or guessed ports.
    try:
        port,route=(profile/'DevToolsActivePort').read_text(encoding='ascii').splitlines()[:2]
        if not 1024<=int(port)<=65535 or not re.fullmatch(r'/devtools/browser/[a-zA-Z0-9-]+',route):return None
        return Pipe('ws://127.0.0.1:'+str(int(port))+route)
    except (OSError,ValueError,websocket.WebSocketException):return None

class Browser:
    def __init__(self, landing, kind='auto', *, trial=None, minimized=False):
        self.kind, exe=choose(kind)
        self.trial=trial
        self.landing=landing
        if not re.fullmatch(r'http://127\.0\.0\.1:\d+/',landing):raise BrowserError('无效的本地面板地址')
        self.profile=(Path(trial) if trial else STATE)/('profile-'+self.kind)
        self.profile.mkdir(exist_ok=True,parents=True)
        self.tabs=set()
        self.sessions={}
        self.attach_lock=threading.Lock()
        self.process=None
        self.home=None
        self.pipe=connect_profile(self.profile) if not trial else None
        if not self.pipe:
            args=[str(exe),'--user-data-dir='+str(self.profile),'--remote-debugging-port=0',
                  '--remote-debugging-address=127.0.0.1','--no-first-run','--no-default-browser-check',
                  '--disable-background-mode','--new-window']
            if trial:args+=['--headless=new','--disable-background-networking','--window-size=1100,900']
            if minimized:args+=['--start-minimized']
            self.process=subprocess.Popen(args+[landing],stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**browser_startup(minimized))
            until=time.monotonic()+22
            while not self.pipe and time.monotonic()<until:
                time.sleep(.15)
                self.pipe=connect_profile(self.profile)
        if not self.pipe:raise BrowserError('无法连接专用浏览器。请关闭 CP33 专用窗口后重试，或换另一款浏览器。')
        self.home=None
        for _ in range(25):
            self.home=next((t['targetId'] for t in self.targets() if t.get('url')==landing),None)
            if self.home:break
            time.sleep(.1)
        if not self.home:self.home=self._create(landing,False)
        if not self.home:
            self.dispose()
            raise BrowserError('专用浏览器没有打开本地面板。')
        if MAC and minimized:
            window=(self.pipe.call('Browser.getWindowForTarget',{'targetId':self.home}) or {}).get('windowId')
            if window:self.pipe.call('Browser.setWindowBounds',{'windowId':window,'bounds':{'windowState':'minimized'}})
        if not trial:write('browser.txt',self.kind)

    def health(self):
        return {'connected':self.pipe.alive,'runtime':'cp33-local','isolated':True}

    def targets(self):
        data=self.pipe.call('Target.getTargets') or {}
        pages=[v for v in data.get('targetInfos',[]) if v['type']=='page']
        # Closing the last window ends the browser on Windows. On macOS the app
        # stays open without pages, so report the same disconnection here.
        if MAC and self.home and 'targetInfos' in data and not pages:self.pipe.close()
        return pages

    def restore(self,bindings):
        # Only reuse pages created by our app, bound to the same task.
        from rules import allowed
        current={r['targetId']:r.get('url','') for r in self.targets()}
        out={}
        for k in URL:
            tid=bindings.get(k)
            if isinstance(tid,str) and tid in current and allowed(k,current[tid]) and tid not in self.tabs:
                out[k]=tid
                self.tabs.add(tid)
            else:out[k]='missing-'+k
        return out

    def _create(self,url,background):
        data=self.pipe.call('Target.createTarget',{'url':url,'background':background},timeout=12) or {}
        tid=data.get('targetId')
        if tid:self.tabs.add(tid)
        return tid

    def new_tab(self,url,background=True):
        if background is not True or url not in URL.values() or self.trial:raise ValueError('Invalid monitor page')
        return self._create(url,True)

    def info(self,tid):
        if tid not in self.tabs and tid!=self.home:return None
        found=(self.pipe.call('Target.getTargetInfo',{'targetId':tid}) or {}).get('targetInfo')
        if not found and MAC:self.targets()
        return found

    def _attach(self,tid):
        if tid not in self.tabs and tid!=self.home:return None
        with self.attach_lock:
            if tid not in self.sessions:
                d=self.pipe.call('Target.attachToTarget',{'targetId':tid,'flatten':True}) or {}
                if d.get('sessionId'):self.sessions[tid]=d['sessionId']
            return self.sessions.get(tid)

    def evaluate(self,tid,expression,timeout=5):
        sid=self._attach(tid)
        if not sid:return None
        result=self.pipe.call('Runtime.evaluate',{'expression':expression,'returnByValue':True,
                    'awaitPromise':True,'userGesture':False},sid,timeout)
        # A timeout is ambiguous. In particular, never retry a click here.
        if not result or result.get('exceptionDetails'):return None
        return result.get('result',{}).get('value')

    def navigate(self,tid,url):
        if url not in (*URL.values(),SHORT):raise ValueError('Unlisted URL')
        if self.evaluate(tid,IDLE_BEFORE_RELOAD,timeout=2) is not True:return False
        return self._navigate(tid,url)

    def _navigate(self,tid,url):
        sid=self._attach(tid)
        if not sid:return False
        result=self.pipe.call('Page.navigate',{'url':url},sid,timeout=25)
        if not result or result.get('errorText'):return False
        # The navigation response can precede the new document. Wait for
        # the requested loader without evaluating scripts on intermediate pages.
        expected=result.get('loaderId')
        if not expected:return True
        until=time.monotonic()+10
        while time.monotonic()<until:
            tree=self.pipe.call('Page.getFrameTree',session=sid,timeout=2) or {}
            main=tree.get('frameTree',{}).get('frame',{})
            if main.get('loaderId')==expected:
                meta=self.pipe.call('Target.getTargetInfo',{'targetId':tid}) or {}
                if meta.get('targetInfo',{}).get('url')==main.get('url') and main.get('url'):return True
            time.sleep(.08)
        return False

    def show(self,key,tabs):
        """Only called from an explicit local click in the desktop controller."""
        if self.trial or key not in ('home','orders','xm','guideRoute'):return
        tid=self.home if key=='home' else tabs.get(key)
        url=(self.info(tid) or {}).get('url','')
        if key=='home':
            if url!=self.landing:self.home=self._create(self.landing,False)
            else:
                self.pipe.call('Target.activateTarget',{'targetId':tid})
                self.pipe.call('Page.reload',session=self._attach(tid))
        elif urlsplit(url).hostname=='m.ecom.mgtv.com':
            self.pipe.call('Target.activateTarget',{'targetId':tid})
        else:self._create(URL[key],False)

    def close_tab(self,tid):
        if tid not in self.tabs:return False
        ok=(self.pipe.call('Target.closeTarget',{'targetId':tid}) or {}).get('success')
        if ok:
            self.tabs.discard(tid)
            self.sessions.pop(tid,None)
        return bool(ok)

    def dispose(self):
        if self.trial and self.process and self.pipe.alive:
            self.pipe.call('Browser.close',timeout=3)
            try:self.process.wait(timeout=6)
            except subprocess.TimeoutExpired:pass
        self.pipe.close()

def open_missing(c,tabs,k,check,save=None):
    check()
    current=c.targets()
    if not current or any(row.get('targetId')==tabs[k] for row in current):return False
    check()
    target=c.new_tab(URL[k],background=True)
    if not target:return False
    tabs[k]=target
    if save:save(tabs)
    else:write('tabs.json',json.dumps(tabs,indent=2))
    return True

def deadline(start,seconds,now=None):
    if now is None:now=time.time()
    return max(start+seconds,now+max(.5,min(2,seconds/2)))
