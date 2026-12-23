"""CP33 Watch: desktop control window and command-line entry point."""
from __future__ import annotations
import argparse
import json
import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from paths import STATE, VERSION, ASSETS
import tickets
from desktop import MAC, Awake, button, font, lock, open_folder, unlock

def parse_args():
    parser=argparse.ArgumentParser(prog='CP33Watch')
    modes=parser.add_mutually_exclusive_group()
    for name in ('read-only','submit-unpaid','stop','self-test','ui-test'):
        modes.add_argument('--'+name,action='store_true')
    parser.add_argument('--browser',choices=('auto','edge','chrome'),default='auto')
    parser.add_argument('--background',action='store_true')
    return parser.parse_args()

class AlreadyRunning(RuntimeError):pass

@contextmanager
def single():
    with (STATE/'watch.lock').open('a+b') as f:
        try:lock(f)
        except OSError:raise AlreadyRunning('已有监测进程。请先停止旧任务。') from None
        try:yield
        finally:unlock(f)

def running():
    try:
        with single():return False
    except AlreadyRunning:return True

def status():
    try:return json.loads((STATE/'status.json').read_text(encoding='utf8'))
    except (OSError,ValueError):return {}

def stop():
    if running():(STATE/'STOP').touch()

def save_error(text):
    (STATE/'last-error.txt').write_text(text,encoding='utf8')

def tell(text,error=False):
    from tkinter import Tk,messagebox
    root=Tk()
    root.withdraw()
    (messagebox.showerror if error else messagebox.showinfo)('CP33 Watch',text,parent=root)
    root.destroy()

def selftest(kind):
    from background import choose
    import rehearsal,watch,stream
    from urllib.request import build_opener, ProxyHandler
    browser=choose(kind)[0]
    result={'version':VERSION,'browser':browser,'ok':False,'mode':'仅本地模拟',
            'time':time.strftime('%Y-%m-%d %H:%M:%S'),'orders':[]}
    report=STATE/f'self-test-{browser}.json'
    def write_report():
        report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    write_report()
    try:
        server=stream.start(0)
        try:
            site='http://127.0.0.1:%d/'%server.server_port
            with build_opener(ProxyHandler({})).open(site,timeout=5) as response:
                if b'CP33' not in response.read():raise RuntimeError('Panel unavailable')
            result['dashboard']=True
        finally:server.shutdown();server.server_close()
        if not watch.popup('本地测试，未下真实订单',urgent=True,dry=True):
            raise RuntimeError('Notification window failed')
        result['notification_window']='已验证隐藏测试窗口'
        for day in (26,27):
            result['orders'].append(rehearsal.run(day,browser,tickets.load()))
            write_report()
        result['ok']=True
    except Exception as exc:
        result['error_type']=type(exc).__name__
        raise
    finally:write_report()
    return '自检通过。两种库存情形均进入模拟待付款，各提交一次，支付零次。\n\n没有向售票平台发出订单。\n报告保存在 '+str(report)

class Session:
    def __init__(self):
        self.browser=None
        self.tabs={}
        self.url=''
        self.error=''
        self.note=''
        self.thread=None
        self.stopping=threading.Event()
        self.authorization=None
        self.recheck=threading.Event()

    def serve(self,kind,auto,background):
        import watch,stream
        from background import Browser
        from report import write
        with single(),Awake():
            if time.time()>=watch.END:
                raise ValueError('CP33 监测已到截止时间。可继续运行离线自检。')
            # An explicit new launch may retire a previous stop flag, never the order lock.
            watch.STOP.unlink(missing_ok=True)
            if self.stopping.is_set():return
            try:server=stream.start()
            except OSError:server=stream.start(0)
            self.url='http://127.0.0.1:%d/'%server.server_port
            write('dashboard.txt',self.url)
            try:
                data={'phase':'启动检查','time':watch.stamp(),'epoch':time.time(),
                      'automatic':'正在连接专用浏览器','orders':'等待核验','pid':os.getpid(),
                      'submit_enabled':auto and self.authorization is None,'sources':{},'days':[26,27],'version':VERSION,
                      'last_alert':'暂无','next':{}}
                watch.update(data)
                self.browser=Browser(self.url,kind,minimized=background)
                try:old=json.loads((STATE/'tabs.json').read_text(encoding='utf8'))
                except (ValueError,OSError):old={}
                self.tabs=self.browser.restore(old if isinstance(old,dict) else {})
                write('tabs.json',json.dumps(self.tabs))
                if self.stopping.is_set():watch.STOP.touch()
                job=watch.Live(self.browser,self.tabs,auto,authorization=self.authorization,recheck=self.recheck,count=tickets.load())
                job.run()
            except Exception as exc:
                data=status()
                data.update(phase='异常停止',automatic='请检查专用浏览器和订单，未自动重试',
                            time=watch.stamp(),epoch=time.time(),note=type(exc).__name__)
                watch.update(data)
                raise
            finally:
                server.shutdown()
                server.server_close()
                if self.browser and self.browser.pipe.alive:self.browser.dispose()
                self.browser=None

    def show(self,key):
        if self.browser:self.browser.show(key,self.tabs)

    def halt(self):
        self.stopping.set()
        stop()

    def launch(self,kind,auto=False,testing=False,setup=False):
        if self.thread and self.thread.is_alive():return
        self.error=self.note=''
        self.stopping.clear()
        self.recheck.clear()
        self.authorization=threading.Event() if setup else None
        def run():
            try:
                if testing:self.note=selftest(kind)
                else:self.serve(kind,auto,False)
            except Exception as exc:
                self.error=describe(exc)
                save_error(self.error)
        self.thread=threading.Thread(target=run,name='CP33-service')
        self.thread.start()

def describe(exc):
    from background import BrowserError
    if isinstance(exc,(BrowserError,AlreadyRunning)):return str(exc)
    if isinstance(exc,ValueError) and str(exc).startswith('CP33'):return str(exc)
    return '运行未完成（'+type(exc).__name__+'）。请检查浏览器后重试，或切换 Edge / Chrome。购买前请先查看小芒订单。'

def window(args):
    import tkinter as tk
    from tkinter import messagebox,ttk
    from wizard import Guide,OPTIONS
    import ctypes
    try:ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:pass
    root=tk.Tk()
    if args.ui_test:root.withdraw()
    root.title('CP33 Watch  ·  本机控制台')
    root.resizable(False,False)
    bg='#f2f6f5'
    ink='#123f3b'
    root.configure(bg=bg)
    root.option_add('*Font',font(10))
    app=Session()
    title=tk.Frame(root,bg=ink,padx=24,pady=16)
    title.pack(fill='x')
    tk.Label(title,text='CP33    /    上海',fg='#bce9d7',bg=ink,font=font(10,'bold')).pack(anchor='w')
    tk.Label(title,text='12 月 26 日或 27 日　普通票',fg='white',bg=ink,font=font(16,'bold')).pack(anchor='w')
    tk.Label(title,text='¥108 / 张   ·   两天都有优先 26 日   ·   本人付款',fg='#ddf4e7',bg=ink).pack(anchor='w',pady=3)
    main=tk.Frame(root,bg=bg,padx=22,pady=15)
    main.pack(fill='both')
    row=tk.Frame(main,bg=bg)
    row.pack(fill='x')
    tk.Label(row,text='专用浏览器',fg=ink,bg=bg).pack(side='left')
    options=OPTIONS
    box=ttk.Combobox(row,values=list(options),state='readonly',width=20)
    box.current(list(options.values()).index(args.browser))
    box.pack(side='right')
    line=tk.Frame(main,bg=bg)
    line.pack(fill='x',pady=(8,0))
    tk.Label(line,text='小芒张数',fg=ink,bg=bg).pack(side='left')
    amount=ttk.Combobox(line,values=list(tickets.OPTIONS),state='readonly',width=20)
    amount.current(tickets.load()-1)
    amount.pack(side='right')
    def pick(event=None):
        tickets.save(tickets.OPTIONS[amount.get()])
        name_auto()
    amount.bind('<<ComboboxSelected>>',pick)
    msg=tk.StringVar(value='请选择运行模式')
    sub=tk.StringVar(value='公开票页可直接监测。小芒自动提交需要登录并预选观演人，人数与张数一致。CPP 票页可能另需登录。')
    tk.Label(main,textvariable=msg,bg=bg,fg=ink,font=font(12,'bold'),anchor='w').pack(fill='x',pady=(16,4))
    tk.Label(main,textvariable=sub,bg=bg,fg='#456660',wraplength=420,justify='left',anchor='nw',height=4).pack(fill='x')
    buttons=tk.Frame(main,bg=bg)
    buttons.pack(fill='x')
    buttons.columnconfigure((0,1),weight=1,uniform='pair')
    busy=False
    testing=False
    closing=False
    guide=None

    def put(text,cmd,r,c,dark=False):
        b=button(buttons,text=text,command=cmd,cursor='hand2',
                    fg='white' if dark else ink,bg=ink if dark else '#dfede8',pady=7,width=19)
        b.grid(row=r,column=c,sticky='ew',padx=3,pady=3)
        return b
    def start(mode,kind=None):
        nonlocal busy,testing
        if busy:return
        if kind:box.current(list(options.values()).index(kind))
        testing=mode=='check'
        if not testing and running():
            console()
            messagebox.showinfo('已在运行','本机已有任务。可打开面板查看或先停止旧任务。',parent=root)
            return
        n=tickets.load()
        if mode=='auto' and not messagebox.askyesno('启用小芒自动提交',
              f'上海 CP33，12 月 26 日或 27 日普通票，同一天共 {n} 张，合计 {tickets.FEE*n} 元。\n\n确认使用专用浏览器中{tickets.people(n)}预选观演人？有票时将提交一次待付款订单，由你本人付款。其他平台只提醒。',parent=root):return
        busy=True
        msg.set('正在本机模拟' if testing else '正在启动')
        sub.set('使用临时浏览器和模拟页面，不访问售票平台。' if testing else '正在连接专用浏览器，请稍候。')
        app.launch(options[box.get()],mode in ('auto','setup'),testing,mode=='setup')
    def console():
        nonlocal guide
        if guide:
            box.current(guide.box.current())
            guide.destroy()
            guide=None
            amount.current(tickets.load()-1)
            name_auto()
        main.pack(fill='both')
    def recheck():
        def return_home():
            app.show('home')
            app.recheck.set()
        threading.Thread(target=return_home,daemon=True).start()
        if guide:guide.labels['note'].set('已请求复查，请保留专用浏览器。')
    def approve():
        if app.authorization is None or app.authorization.is_set():return
        n=tickets.load()
        if not messagebox.askyesno('启用小芒单次提交',
                f'请确认已在小芒核对{tickets.people(n)}预选人。12 月 26 日或 27 日，108 元普通票，同一天共 {n} 张，合计 {tickets.FEE*n} 元。可买时将自动提交一次订单，付款由你完成。现在启用吗？',
                default='no',parent=root):return
        s=status()
        if (not busy or testing or not app.thread.is_alive() or s.get('pid')!=os.getpid()
                or s.get('setup_step')!='ready' or not s.get('setup_pending')
                or time.time()-s.get('epoch',0)>20 or app.stopping.is_set()):
            messagebox.showinfo('请重新核对','当前核验结果已变化，尚未启用。请等待复查。',parent=root)
            return
        app.authorization.set()
        recheck()
        console()
        msg.set('已确认，正在更新监测状态')
    def open_guide():
        nonlocal guide
        if guide:return
        if busy and (not app.authorization or app.authorization.is_set()):return
        main.pack_forget()
        guide=Guide(root,options[box.get()],dict(start=start,show=show,recheck=recheck,approve=approve,console=console))
        if busy:
            guide.set_page('connecting',2,'正在核对','请稍候。','',('等待核验',None),None,('返回控制台',console))
    def stop_clicked():
        if busy and not testing:app.halt()
        else:stop()
        msg.set('正在停止，请稍候')
    def show(key):
        if app.browser:
            threading.Thread(target=app.show,args=(key,),daemon=True).start()
        elif key=='home':
            import re,webbrowser
            try:url=(STATE/'dashboard.txt').read_text(encoding='utf8').strip()
            except OSError:return
            if re.fullmatch(r'http://127\.0\.0\.1:\d+/',url):webbrowser.open(url)
    def close():
        nonlocal closing
        if busy:
            if testing:
                msg.set('自检完成后退出')
                closing=True
                return
            if not messagebox.askyesno('停止监测','退出会停止本次监测。若要继续运行，请取消并最小化窗口。',parent=root):return
            closing=True
            app.halt()
        else:root.destroy()

    manage=[put('仅监测',lambda:start('read'),0,0),
            put('小芒自动提交',lambda:start('auto'),0,1,True),
            put('本机模拟自检',lambda:start('check'),1,0)]
    def name_auto():manage[1].configure(text=f'小芒自动提交 {tickets.load()} 张')
    name_auto()
    dashboard=put('打开实时面板',lambda:show('home'),1,1)
    login=put('小芒登录与订单',lambda:show('orders'),2,0)
    xm=put('查看小芒商品',lambda:show('xm'),2,1)
    put('打开数据目录',lambda:open_folder(STATE),3,0)
    halt=put('停止监测',stop_clicked,3,1)
    links=tk.Frame(main,bg=bg)
    links.pack(fill='x',pady=(4,0))
    setup_button=button(links,text='打开使用向导',command=open_guide,fg=ink,bg=bg,cursor='hand2')
    setup_button.pack(side='left')
    if (ASSETS/'licenses').is_dir():
        button(links,text='开源许可',command=lambda:open_folder(ASSETS/'licenses'),
                  fg=ink,bg=bg,cursor='hand2').pack(side='right')
    tk.Label(main,text='只在有票或确认待付款时弹窗。监测时可最小化此窗口。',fg='#486b64',bg=bg,
              font=font(9)).pack(anchor='w',pady=(13,2))
    def tick():
        nonlocal busy,testing
        if busy and not app.thread.is_alive():
            busy=False
            was_test=testing
            testing=False
            if closing:root.destroy();return
            if guide:
                if was_test:guide.tested(app.error)
                elif app.error:guide.start(app.error)
                else:console()
            msg.set('运行未完成' if app.error else '自检通过' if app.note else '已停止')
            sub.set(app.error or app.note or '当前已停止。如有提交记录，请查看小芒订单。')
        active=running()
        if not testing and active:
            s=status()
            if not busy or s.get('pid')==os.getpid():
                if guide and busy and s.get('setup_pending'):guide.update(s)
                mode='等待向导确认' if s.get('setup_pending') else f"自动提交 {s.get('ticket_limit',1)} 张" if s.get('submit_enabled') else '仅监测'
                msg.set(mode+'  ·  '+str(s.get('phase','启动中')))
                sub.set(str(s.get('automatic',''))+'\n'+str(s.get('orders',''))+'\n更新于 '+str(s.get('time','')))
        elif not busy and not app.note and not app.error:
            msg.set('未运行  ·  请选择模式')
        for b in manage:b.configure(state='disabled' if busy or active else 'normal')
        resume=busy and app.authorization is not None and not app.authorization.is_set()
        setup_button.configure(state='normal' if resume or not (busy or active) else 'disabled',
                               text='继续购票设置' if resume else '打开使用向导')
        for b in (box,amount):b.configure(state='disabled' if active or busy else 'readonly')
        for b in (login,xm):b.configure(state='normal' if app.browser and not testing else 'disabled')
        for b in (dashboard,halt):b.configure(state='normal' if active else 'disabled')
        root.after(800,tick)
    root.protocol('WM_DELETE_WINDOW',close)
    if MAC:
        # Command-Q must follow the same stop confirmation as the close button.
        root.createcommand('::tk::mac::Quit',close)
        root.createcommand('::tk::mac::ReopenApplication',root.deiconify)
    if not (args.read_only or args.submit_unpaid) and (args.ui_test or not running()):open_guide()
    tick()
    if args.ui_test:
        if not guide:raise RuntimeError('Setup wizard missing')
        for stage in ('login','viewer','ready','locked'):
            guide.update({'setup_step':stage})
            root.update_idletasks()
            if guide.phase!=stage or root.winfo_reqwidth()<260:raise RuntimeError('Setup wizard failed')
        console()
        root.update_idletasks()
        if root.winfo_reqwidth()<260:raise RuntimeError('UI layout failed')
        root.destroy()
        return
    if args.read_only or args.submit_unpaid:
        root.after(100,lambda:start('auto' if args.submit_unpaid else 'read'))
    root.mainloop()

def main():
    STATE.mkdir(parents=True,exist_ok=True)
    if sys.argv[1:2]==['--alert']:
        sys.argv.pop(1)
        import alert
        return 0
    args=parse_args()
    try:
        if args.stop:stop()
        elif args.self_test:
            report=selftest(args.browser)
            if not args.background:tell(report)
        elif args.background:
            if not (args.read_only or args.submit_unpaid):raise ValueError('CP33 后台启动需选择模式')
            Session().serve(args.browser,args.submit_unpaid,True)
        else:window(args)
        return 0
    except Exception as exc:
        desc=describe(exc)
        save_error(desc)
        if not args.background and not args.ui_test:tell(desc,True)
        if sys.stderr:print(desc,file=sys.stderr)
        return 2

if __name__=='__main__':raise SystemExit(main())
