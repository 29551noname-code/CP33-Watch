"""The first window is a setup assistant. No network calls on the Tk thread."""
import tkinter as tk
from tkinter import ttk
import webbrowser
from desktop import MAC,button,font
import tickets

BG='#f2f6f5'
INK='#123f3b'
TEXT='#385754'
DARK='#124b42'
OPTIONS={'自动选择':'auto','Microsoft Edge':'edge','Google Chrome':'chrome'}

class Guide:
    def __init__(self,root,kind,actions):
        self.actions=actions
        self.area=tk.Frame(root,bg=BG,padx=23,pady=17)
        self.area.pack(fill='both')
        self.phase=''
        self.labels={}
        def label(key,**kw):
            self.labels[key]=tk.StringVar()
            tk.Label(self.area,textvariable=self.labels[key],bg=BG,justify='left',anchor='w',
                     wraplength=450,**kw).pack(fill='x',pady=(0,6))
        label('step',fg='#297363',font=font(10,'bold'))
        bar=tk.Frame(self.area,bg=BG)
        bar.pack(fill='x',pady=(0,14))
        self.parts=[]
        for i in range(4):
            part=tk.Frame(bar,bg='#d5e5e0',height=4,width=100)
            part.pack(side='left',fill='x',expand=True,padx=(0,3))
            self.parts.append(part)
        label('title',fg=INK,font=font(15,'bold'))
        label('body',fg=TEXT)
        self.middle=tk.Frame(self.area,bg=BG)
        self.middle.pack(fill='x',pady=(4,6))
        self.box=ttk.Combobox(self.middle,values=list(OPTIONS),state='readonly',width=25)
        self.box.current(list(OPTIONS.values()).index(kind))
        self.count=ttk.Combobox(self.middle,values=list(tickets.OPTIONS),state='readonly',width=25)
        self.count.current(tickets.load()-1)
        self.count.bind('<<ComboboxSelected>>',lambda e:tickets.save(tickets.OPTIONS[self.count.get()]))
        label('note',fg='#765029')
        self.buttons=tk.Frame(self.area,bg=BG)
        self.buttons.pack(fill='x')
        self.first=button(self.buttons,fg='white',bg=DARK,activebackground='#25675a',
              activeforeground='white',pady=9,cursor='hand2',font=font(11,'bold'))
        self.first.pack(fill='x',pady=(5,3))
        self.second=button(self.buttons,fg=INK,bg='#dfede8',pady=7,cursor='hand2')
        self.second.pack(fill='x',pady=(3,0))
        self.alt=button(self.area,fg=TEXT,bg=BG,activebackground=BG,cursor='hand2')
        self.alt.pack(pady=(5,0))
        self.start()

    def set_page(self,phase,n,title,body,note,first,second,alt=None):
        self.phase=phase
        for i,part in enumerate(self.parts):part.configure(bg='#267967' if i<n else '#d5e5e0')
        for key,value in [('step',f'使用向导    {n} / 4'),('title',title),('body',body),('note',note)]:
            self.labels[key].set(value)
        for box in (self.box,self.count):
            if phase=='start':box.pack(anchor='w',pady=(0,6))
            else:box.pack_forget()
        for widget,pair in ((self.first,first),(self.second,second),(self.alt,alt)):
            label,fn=pair or ('',None)
            widget.configure(text=label,command=fn or (lambda:None),state='normal' if fn else 'disabled')
    def start(self,reason=''):
        from background import installed
        if not installed():
            self.set_page('install',1,'需要桌面浏览器','请先从官网安装 Edge 或 Chrome。安装后回到这个窗口，点击重新检测。','',
                ('下载 Microsoft Edge',lambda:webbrowser.open('https://www.microsoft.com/edge/download')),
                ('下载 Google Chrome',lambda:webbrowser.open('https://www.google.com/chrome/')),
                ('已安装，重新检测',self.start))
            return
        self.set_page('start',1,'先检查这台电脑',
            '请选择桌面浏览器。程序会在临时窗口模拟两天的购票流程，检查能否进入待付款和发出提醒。无需登录，不会产生真实订单。',
            reason or ('无需安装 Codex 或浏览器扩展。' if MAC else '无需安装 Python、Codex 或浏览器扩展。'),
            ('开始本机自检',self.test),('只看余票，直接开始监测',lambda:self.begin('read')),
            ('已熟悉设置，打开控制台',self.actions['console']))
    def test(self):
        self.set_page('testing',1,'正在本机模拟',
            '检查浏览器、实时面板和提醒窗口，再分别测试两天都有票、仅 27 日有票。','请等自检结束，通常需要几十秒。',('自检进行中…',None),None)
        self.actions['start']('check',OPTIONS[self.box.get()])
    def tested(self,error):
        if error:
            self.start(error+' 可切换浏览器后重新自检。')
            return
        self.set_page('tested',1,'自检通过，选择运行方式',
            '模拟订单已到待付款，两次都没有点击支付。正式购票还要看平台库存、登录和预选状态。','下一步只核验小芒账号，最后一步才会启用自动提交。',
            ('继续设置小芒购票',lambda:self.begin('setup')),
            ('只监测各平台余票',lambda:self.begin('read')),('打开控制台',self.actions['console']))
    def begin(self,mode):
        kind=OPTIONS[self.box.get()]
        if mode=='read':self.actions['console']()
        else:
            self.set_page('connecting',2,'正在打开专用浏览器','请保留新窗口，稍后在这里按提示登录。','此时不会自动购票。',('连接中…',None),None,('打开控制台',self.actions['console']))
        self.actions['start'](mode,kind)
    def update(self,state):
        stage=state.get('setup_step')
        if stage not in ('login','viewer','ready','locked'):return
        o=state.get('orders','')
        auto=state.get('automatic','')
        message=o if stage=='login' else auto
        if self.phase==stage:
            if stage!='ready':self.labels['note'].set(message)
            return
        console=('返回控制台，保持当前状态',self.actions['console'])
        if stage=='login':
            self.set_page('login',2,'在专用浏览器登录小芒',
                '打开小芒订单页，在官网完成登录。看到“全部”订单后回到此窗口，点击下方的“已登录”。请勿发送手机号、证件号或验证码。',message,
                ('打开小芒登录与订单',lambda:self.actions['show']('orders')),
                ('已登录，检查订单',self.actions['recheck']),console)
        elif stage=='viewer':
            who='一位' if tickets.load()==1 else '两位'
            self.set_page('viewer',3,f'核对{who}预选观演人',
                f'在小芒预选页核对并保存{who}观演人，人数要正好。完成后回到这里复查。若商品下架或暂未开放预选，请保留监测窗口等待。',message,
                ('打开小芒预选页',lambda:self.actions['show']('guideRoute')),
                ('预选已保存，重新核验',self.actions['recheck']),console)
        elif stage=='locked':
            self.set_page('locked',4,'请先查看小芒订单',
                '发现订单或之前的提交记录，已禁止再次提交。请在官方订单页核实结果。',message,
                ('打开小芒订单',lambda:self.actions['show']('orders')),('查看控制台',self.actions['console']))
        else:
            n=tickets.load()
            self.set_page('ready',4,'核验通过，请确认购票信息',
                f'小芒已核实{tickets.people(n)}预选观演人，全部订单为空。\n12 月 26 日或 27 日普通票，同一天共 {n} 张，合计 {tickets.FEE*n} 元。两天都有票时优先 26 日。',
                '启用后只尝试提交一次。确认待付款后会弹窗，付款由你完成。其他平台仅提醒。',
                ('确认并启用小芒自动提交',self.actions['approve']),
                ('查看已预选观演人',lambda:self.actions['show']('guideRoute')),console)
    def destroy(self):
        self.area.destroy()
