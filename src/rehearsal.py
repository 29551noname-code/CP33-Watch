"""End-to-end rehearsal. Only localhost DOM, synthetic buyer, temporary order lock."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread, Event
from unittest.mock import patch
from urllib.parse import urlsplit
import json, time, sys
import watch as w
from background import Browser

ORIGIN='https://m.ecom.mgtv.com'
CSS="""<style>body{font:16px 'Microsoft YaHei UI',sans-serif;color:#183e39;margin:0;background:#edf4f2}
main{width:420px;padding:25px;background:#edf4f2}aside{border-radius:12px;padding:18px 20px;background:#fff}
header{padding:9px 14px;background:#184c46;color:white;font-weight:600;border-radius:8px;margin-bottom:14px}
h2{margin:4px 0 10px;font-size:23px}b{color:#086c55}p{margin:8px 0 0;color:#46645d}
button,.footer-btn,.sku-item,.common-btn{border:0;border-radius:8px;padding:8px;font-size:16px;background:#e7eee9;margin:8px 0}
.active,button{color:#fff;background:#286154}.order-item div{margin:7px 0}small{color:#8f4e05}</style>"""
TOP='<main id="demo"><header>CP33　·　本地模拟测试　/　未下真实订单</header><aside id="app">'
GUIDE="""<div class="presets-viewer"><div class="presets-ok"><div class="text">已预选</div></div>
%s</div>"""
PERSON='<div class="setting-item spec-info"><p class="item-line">观演人：%s</p><p class="item-line">身份证：%s</p></div>'
PEOPLE=[('测试甲','11*************22'),('测试乙','33*************44')]
ENTRY="""<div class="ticket-content-box"><div class="base-info"><div class="price-wrap">¥108</div></div>
<div class="guide-box"><div class="right"><span class="btn">已设置</span></div></div>
<div class="address-box"><span class="left">国家会展中心（上海）</span></div></div>
<div class="ticket-time">12.26~12.27</div>
<div class="m-footer__content-right"><button id="go" class="base-btn common-btn">立即购票</button></div>"""
SCRIPT="""<script>
const app=document.getElementById('app');
window.stats={entry:0,day:0,plus:0,confirm:0,submit:0,pay:0};
const expected=EXPECTED_DAY,count=TICKETS,people=PEOPLE;
// Same rule as the shop: choosing a day resets the amount to one.
const most=day=>count===2&&expected===27&&day===26?1:4;
document.querySelector('#go').onclick=()=>{
 stats.entry++;
 setTimeout(()=>{
 app.insertAdjacentHTML('beforeend','<div class="van-popup--bottom common-pop">2026上海动漫文化博览会<b class="buy-price">¥108</b><div class="sku-item">12月26日 day1</div><div class="sku-item active">12月27日 day2</div><div class="m-steper"><i class="m-steper__minus m-steper__minus--disabled">－</i><input type="text" class="m-steper__input" readonly value="1"><i class="m-steper__plus">＋</i></div><div class="footer-btn">立即购买</div></div>');
 const qty=document.querySelector('.m-steper__input'),plus=document.querySelector('.m-steper__plus');
 plus.onclick=()=>{
   const day=document.querySelector('.sku-item.active')===document.querySelector('.sku-item')?26:27;
   if(+qty.value<most(day)){qty.value=+qty.value+1;stats.plus++;}
 };
 if(expected===27&&count===1){
   document.querySelector('.sku-item').className='sku-item active out-stock';
   document.querySelectorAll('.sku-item')[1].className='sku-item';
 }
 for(const d of document.querySelectorAll('.sku-item'))d.onclick=function(){
   stats.day++; document.querySelector('.sku-item.active').classList.remove('active');this.classList.add('active');
   qty.value='1';plus.classList.toggle('m-steper__plus--disabled',most(this===document.querySelector('.sku-item')?26:27)<2);
 };
 document.querySelector('.footer-btn').onclick=()=>{
   stats.confirm++;
   if(document.querySelector('.sku-item.active')!==document.querySelectorAll('.sku-item')[expected-26])throw Error('wrong day');
   app.innerHTML='正在加载确认页…';
   setTimeout(()=>{
    history.pushState(null,'','/order-confirm');document.title='确认订单';
    app.innerHTML='<h2>确认订单</h2><div>2026上海动漫文化博览会</div><div class="ticket-spec-item">12月26日 day1 普通票 x'+count+'张</div><div class="audience"><div class="title">实名观演人</div><div>请选择'+count+'位：入场需携带对应证件</div><button>添加观演人</button>'+people.map(p=>'<div class="item"><div class="name">'+p[0]+'</div><div class="idcard">身份证 '+p[1]+'</div></div>').join('')+'</div><footer><div style="font-size:0"><span>共'+count+'件 实付金额</span><span>￥</span><span>'+108*count+'</span><span>.00</span></div><button class="submit-btn">提交订单</button></footer>';
    document.querySelector('.submit-btn').onclick=()=>{
     stats.submit++;history.pushState(null,'','/payment');document.title='模拟收银台';
     app.innerHTML='<h2>模拟收银台</h2><p>2026上海动漫文化博览会</p><p>12 月 26 日　普通票 × '+count+'</p><h2>待付款　¥'+108*count+'.00</h2><button id="pay">立即支付</button><p><small>仅测试页面跳转，不连接小芒或支付渠道。</small></p>';
     document.querySelector('#pay').onclick=()=>stats.pay++;
    };
   },1900);
 };
 },1700);
};
</script>"""
LIST="""<div class="order-list-header"><div class="tab-items"><span class="tab-item active">全部</span></div></div>
<div class="order-list-content">%s</div>"""
PENDING="""<div class="order-item"><h2>待付款</h2><div>2026上海动漫文化博览会</div><div>12月26日 day1 普通票 ×TICKETS</div><b>合计 ¥TOTAL.00</b></div>
<p><small>前两次查单为空，第三次才显示模拟订单。</small></p>"""

class Pages(BaseHTTPRequestHandler):
    script=SCRIPT
    def log_message(self,*args):pass
    def do_GET(self):
        script=''
        if self.path=='/':body='Offline CP33 test'
        elif self.path=='/good-detail/279514':
            body,script=ENTRY,(self.script.replace('EXPECTED_DAY',str(self.server.day)).replace('TICKETS',str(self.server.count))
                .replace('PEOPLE',json.dumps(PEOPLE[:self.server.count],ensure_ascii=False)))
            if self.server.day==27:
                script=script.replace('12月26日 day1 普通票','12月27日 day2 普通票').replace('12 月 26 日　普通票','12 月 27 日　普通票')
        elif self.path.startswith('/grab-guide?goods_id=279514&act_id=1096'):body=GUIDE%''.join(PERSON%p for p in PEOPLE[:self.server.count])
        elif self.path=='/order-list':
            if self.server.submitted:self.server.reads+=1
            pending=PENDING if self.server.day==26 else PENDING.replace('12月26日 day1','12月27日 day2')
            pending=pending.replace('TICKETS',str(self.server.count)).replace('TOTAL',str(108*self.server.count))
            body=LIST%(pending if self.server.reads>=3 else '<div class="em-empty__text">没有相关订单</div>')
        else:self.send_error(404);return
        doc='<!doctype html><meta charset="utf-8"><title>2026上海动漫文化博览会</title>'+CSS+TOP+body+'</aside></main>'+script
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; connect-src 'none'")
        self.end_headers()
        self.wfile.write(doc.encode('utf8'))

class LocalOnly(Browser):
    def __init__(self,server,folder,kind):
        self.here='http://127.0.0.1:%d'%server.server_port
        super().__init__(self.here+'/',kind,trial=folder)
        self.owned=set()
    def new_tab(self,url,background=True):
        if url not in [w.URL[k] for k in ('xm','orders','guideRoute')] or not background:raise ValueError()
        url=url.replace(ORIGIN,self.here)
        assert url.startswith(self.here+'/')
        t=self._create(url,True)
        assert t
        self.owned.add(t)
        for _ in range(60):
            if (super().info(t) or {}).get('url')==url and super().evaluate(t,'document.hidden && document.readyState==="complete"'):return t
            time.sleep(.12)
        raise RuntimeError('test tab not ready')
    def local_url(self,t):
        assert t in self.owned
        u=(super().info(t) or {}).get('url','')
        if not u.startswith(self.here+'/'):raise RuntimeError('non-test target')
        return u
    def info(self,t):return {'url':self.local_url(t).replace(self.here,ORIGIN,1)}
    def navigate(self,t,url):
        assert self.info(t)['url']==url and url in (w.URL['orders'],w.URL['guideRoute'])
        return self._navigate(t,url.replace(ORIGIN,self.here,1))
    def evaluate(self,t,expression,timeout=5):
        self.local_url(t)
        result=super().evaluate(t,expression,timeout=timeout)
        if expression.startswith(w.order.JS) and not w.order.valid_ref(result):
            print('local DOM',expression[len(w.order.JS):].split(',')[0],result,flush=True)
        return result
    def close_owned(self):
        for t in self.owned:
            if (super().info(t) or {}).get('url','').startswith(self.here+'/') and super().evaluate(t,'document.hidden && !!document.querySelector("#demo")'):
                self.close_tab(t)
        for _ in range(35):
            if not self.owned.intersection(r['targetId'] for r in self.targets()):return
            time.sleep(.1)
        raise RuntimeError('test tab still open')

def run(day, kind="auto", count=1):
    if not __debug__:raise RuntimeError("Self-test requires assertions")
    with ThreadingHTTPServer(('127.0.0.1',0),Pages) as srv,TemporaryDirectory() as d,ExitStack() as stack:
        srv.submitted=False
        srv.day=day
        srv.count=count
        srv.reads=0
        Thread(target=srv.serve_forever,daemon=True).start()
        stack.callback(srv.shutdown)
        c=LocalOnly(srv,d,kind)
        stack.callback(c.dispose)
        assert w.verify(c.health())
        stack.callback(c.close_owned)
        tabs={k:c.new_tab(w.URL[k]) for k in ('orders','guideRoute','xm')}
        steps=[]
        def update(s):
            stage=s.get('checkout')
            if stage and (not steps or steps[-1]!=stage):steps.append(stage)
            if stage=='submitted':
                assert c.evaluate(tabs['xm'],'window.stats.submit')==1
                srv.submitted=True
        for obj,key,value in [(w.order,'LOCK',Path(d)/'only-once'),(w,'STOP',Path(d)/'stop'),(w,'OLD',Path(d)/'legacy'),
            (w,'END',time.time()+75),(w,'update',update),(w,'log',print),
            (w,'XJS',w.XJS.replace(ORIGIN,c.here)),(w.order,'JS',w.order.JS.replace(ORIGIN,c.here))]:
            stack.enter_context(patch.object(obj,key,value))
        popup=stack.enter_context(patch.object(w,'popup',return_value=True))
        gate=Event()
        job=w.Live(c,tabs,True,Path(d)/'test.sqlite',authorization=gate,count=count)
        stack.callback(job.db.close)
        job.ordercheck(refresh=False)
        job.xmstep()
        job.save()
        assert job.state['setup_step']=='ready' and not job.enabled()
        assert c.evaluate(tabs['xm'],'window.stats.entry')==0 and not w.order.LOCK.exists()
        gate.set()
        job.xmstep()
        waits=0
        while job.continuing:
            job.wait(.26)
            waits+=1
            job.schedule('xm')
        print('checkpoints',steps,flush=True)
        assert waits>=1 and job.tracking and job.cashier and w.order.LOCK.exists()
        assert job.state['checkout']=='checking' and srv.reads==1
        assert urlsplit(c.local_url(tabs['xm'])).path=='/payment'
        
        for expected in ('checking','pending','pending'):
            job.poll_receipt()
            assert job.state['checkout']==expected and not job.end_now
        
        assert steps==['sku','review','submitted','cashier','checking','pending']
        assert any('已在小芒订单列表核实' in i.args[0] and i.kwargs['urgent'] for i in popup.call_args_list)
        popup.assert_called_once()
        assert job.od.day==day and job.state['chosen_day']==day and f'{day} 日' in popup.call_args.args[0]
        assert f'day={day} tickets={count} ' in w.order.LOCK.read_text(encoding='utf8')
        counts=c.evaluate(tabs['xm'],'window.stats')
        assert counts==dict(entry=1,day=2 if count==2 and day==27 else 1,plus=count-1,confirm=1,submit=1,pay=0)
        assert srv.reads==4 and job.confirmed=='pending'
        assert not job.acquire(dict(state='entry',kind='buy',idle=True,preset=True,hidden=True,stamp=4))
        result=dict(mode='本地模拟，不代表真实订单',tickets=count,available=[26,27] if day==26 else [27],chosen_day=day,time=w.stamp(),steps=steps,waiting_cycles=waits,
          receipt=['empty','empty','pending','pending'],counts=counts,urgent_reminder=True,reading_continues=True,
          clicks_before_approval=0)
    print(json.dumps(result,ensure_ascii=False))
    return result

if __name__=='__main__':
    for count in (1,2):
        for day in (26,27):run(day,count=count)

