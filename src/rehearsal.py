"""End-to-end rehearsal. Only localhost DOM, synthetic buyer, temporary order lock."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread, Event
from unittest.mock import patch
from urllib.parse import urlsplit
import json, time, sys
import watch as w
from background import Browser, TrialDirectory

ORIGIN='https://m.ecom.mgtv.com'
CSS="""<style>.sku-item.out-stock::before,.sku-item.css-empty::after{content:"缺货";position:absolute}
.will-sale .buy-txt{opacity:.4}.gray{color:#666}body{font:16px 'Microsoft YaHei UI',sans-serif;color:#183e39;margin:0;background:#edf4f2}
main{width:420px;padding:25px;background:#edf4f2}aside{border-radius:12px;padding:18px 20px;background:#fff}
header{padding:9px 14px;background:#184c46;color:white;font-weight:600;border-radius:8px;margin-bottom:14px}
h2{margin:4px 0 10px;font-size:23px}b{color:#086c55}p{margin:8px 0 0;color:#46645d}
button,.footer-btn,.sku-item,.common-btn{border:0;border-radius:8px;padding:8px;font-size:16px;background:#e7eee9;margin:8px 0}
.active,button{color:#fff;background:#286154}.order-item div{margin:7px 0}small{color:#8f4e05}</style>"""
TOP='<main id="demo"><header>CP33　·　本地模拟测试　/　未下真实订单</header><aside id="app">'
GUIDE="""<div class="presets-viewer"><div class="presets-ok"><div class="text">已预选</div></div>
<div class="spec-info"><div class="item-line">观演人：测试甲</div><div class="item-line">身份证：11*************22</div></div></div>"""
ENTRY="""<div class="ticket-content-box"><div class="base-info"><div class="price-wrap">¥108</div></div>
<div class="guide-box"><div class="right"><span class="btn">已设置</span></div></div>
<div class="address-box"><span class="left">国家会展中心（上海）</span></div></div>
<div class="ticket-time">12.26~12.27</div>
<div class="m-footer__content-right"><div id="go" class="base-btn common-btn">立即购买</div></div>"""
NOTICE="""<div id="shade" class="van-overlay" style="position:fixed;inset:0;opacity:0"></div>
<div class="em-modal van-popup--center" style="position:fixed;inset:10px;opacity:0">
<div class="notice-modal-wrap"><div class="title">实名制观演</div><div class="subinfo">
1.本活动需要实名制购票及入场。<br>2.观演请本人携带购票时填写证件验证入场。<br>3.购票完成后观演人信息不可更改，门票不可转让。
</div><div class="sure-btn confirm-btn">知道了</div></div></div>"""
CONFIRM='<h2>确认订单</h2><div>2026上海动漫文化博览会</div><div>12月26日 day1 普通票</div><div>¥108 ×1</div><div>观演人：测试甲</div><div>身份证：11*************22</div><div>合计 ￥108.00</div>'
SUBMIT='<button class="submit-btn">提交订单</button>'
SKU_WARNING='<div class="warn-tips"><p class="warn"><span class="txt">友情提示：若商品订购数量和频次超出合理范围，经小芒平台系统判定，订单将会被取消。</span></p></div>'
SKU_BUY='<button class="footer-btn">立即购买</button>'
SCRIPT="""<script>
const app=document.getElementById('app');
window.stats={entry:0,day:0,confirm:0,submit:0,pay:0};
const expected=EXPECTED_DAY;
window.notices=0;
if(expected===27){
 document.querySelector('.confirm-btn').onclick=()=>{
   window.notices++;
   document.querySelector('.em-modal').remove();
   document.querySelector('#shade').remove();
 };
}
document.querySelector('#go').onclick=()=>{
 stats.entry++;
 setTimeout(()=>{
 app.insertAdjacentHTML('beforeend','<div class="van-popup--bottom common-pop" role="dialog" tabindex="0">2026上海动漫文化博览会<b class="buy-price">¥108</b><div class="sku-item">12月26日 day1</div><div class="sku-item active">12月27日 day2</div><input type="number" value="1">DEMO_SKU_FOOTER</div>');
 if(expected===27){
   document.querySelector('.sku-item').className='sku-item active out-stock';
   document.querySelectorAll('.sku-item')[1].className='sku-item';
 }
 for(const d of document.querySelectorAll('.sku-item'))d.onclick=function(){
   stats.day++; document.querySelector('.sku-item.active').classList.remove('active');this.classList.add('active');
 };
 document.querySelector('.footer-btn').onclick=()=>{
   stats.confirm++;
   if(document.querySelector('.sku-item.active')!==document.querySelectorAll('.sku-item')[expected-26])throw Error('wrong day');
   app.innerHTML='正在加载确认页…';
   setTimeout(()=>{
    history.pushState(null,'','/order-confirm');document.title='确认订单';
    app.innerHTML='DEMO_CONFIRM';
    document.querySelector('.submit-btn').onclick=()=>{
     stats.submit++;history.pushState(null,'','/payment');document.title='模拟收银台';
     app.innerHTML='<h2>模拟收银台</h2><p>2026上海动漫文化博览会</p><p>12 月 26 日　普通票 × 1</p><h2>待付款　¥108.00</h2><button id="pay">立即支付</button><p><small>仅测试页面跳转，不连接小芒或支付渠道。</small></p>';
     document.querySelector('#pay').onclick=()=>stats.pay++;
    };
   },1900);
 };
 },1700);
};
</script>""".replace('DEMO_CONFIRM',CONFIRM+SUBMIT).replace('DEMO_SKU_FOOTER',SKU_WARNING+SKU_BUY)
LIST="""<div class="order-list-header"><div class="tab-items"><span class="tab-item active">全部</span></div></div>
<div class="order-list-content">%s</div>"""
PENDING="""<div class="order-item"><h2>待付款</h2><div>2026上海动漫文化博览会</div><div>12月26日 day1 普通票 ×1</div><b>合计 ¥108.00</b></div>
<p><small>前两次查单为空，第三次才显示模拟订单。</small></p>"""

class Pages(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        script=''
        if self.path=='/':body='Offline CP33 test'
        elif self.path=='/good-detail/279514':
            body,script=ENTRY,SCRIPT.replace('EXPECTED_DAY',str(self.server.day))
            if self.server.day==27:
                body+=NOTICE
                script=script.replace('12月26日 day1 普通票','12月27日 day2 普通票').replace('12 月 26 日　普通票','12 月 27 日　普通票')
        elif self.path.startswith('/grab-guide?goods_id=279514&act_id=1096'):body=GUIDE
        elif self.path=='/order-list':
            if self.server.submitted:self.server.reads+=1
            pending=PENDING if self.server.day==26 else PENDING.replace('12月26日 day1','12月27日 day2')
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

def check_product_styles(c,tab,job):
    """Test only the synthetic product, never the live store or checkout."""
    assert isinstance(c,LocalOnly) and c.local_url(tab)==c.here+'/good-detail/279514'
    c.evaluate(tab,"""(()=>{
      const f=document.querySelector('.m-footer__content-right');
      window.demoButton=f.firstElementChild;
      window.testClicks=0;
      f.innerHTML='<div class="base-btn ticket-sale"><div class="btn-title">已预约</div><div class="btn-subtitle">12月23日 18:00开抢</div></div>';
      f.firstChild.onclick=()=>testClicks++;
    })()""")
    assert job.xread().get('kind')=='next_round'
    c.evaluate(tab,"document.querySelector('.btn-subtitle').textContent='距开始 00:00:01'")
    assert job.xread().get('kind')=='next_round'
    c.evaluate(tab,"""(()=>{
      const e=document.querySelector('.ticket-sale');
      e.className='base-btn common-btn will-sale';
      e.innerHTML='<span class="buy-txt">立即购买</span>';
    })()""")
    assert job.xread()['state']=='no_store'
    assert job.od.js(tab,'open')!='opened'
    c.evaluate(tab,"document.querySelector('.m-footer__content-right').replaceChildren(window.demoButton)")
    assert job.xread()['state']=='entry'
    c.evaluate(tab,"""(()=>{
      const box=document.createElement('div');
      box.className='van-popup--bottom common-pop';
      box.innerHTML='<b>2026上海动漫文化博览会</b><div class="buy-price">¥108</div><div class="sku-item active out-stock">12月26日 day1</div><input type="number" value="1"><button class="footer-btn">确认购票</button>';
      document.getElementById('app').append(box);
      box.querySelector('.footer-btn').onclick=()=>testClicks++;
      window.demoBox=box;
    })()""")
    assert c.evaluate(tab,"document.querySelector('.sku-item').innerText")=='12月26日 day1'
    assert '缺货' in c.evaluate(tab,"getComputedStyle(document.querySelector('.sku-item'),'::before').content")
    for token in ('out-stock','css-empty','disabled','sold-out'):
        c.evaluate(tab,"document.querySelector('.sku-item').className='sku-item active "+token+"'")
        snap=job.xread()
        assert snap['day']=='unavailable',(token,snap['day'])
        assert job.od.js(tab,'sku')=='noDay',token
    c.evaluate(tab,"document.querySelector('.sku-item').className='sku-item active';document.querySelector('.footer-btn').classList.add('gray')")
    assert job.xread()['day']!='selected'
    assert job.od.js(tab,'sku')=='handoff'
    c.evaluate(tab,"document.querySelector('.footer-btn').classList.remove('gray')")
    assert job.xread()['day']=='selected'
    # Only the exact non-interactive platform warning may contain “取消”.
    c.evaluate(tab,"demoBox.querySelector('.footer-btn').remove();demoBox.addEventListener('click',()=>window.testClicks++,true)")
    base=c.evaluate(tab,'demoBox.innerHTML')
    for suffix,expected in (
        (SKU_WARNING+'<button>取消</button>'+SKU_BUY,('ambiguous',)),
        (SKU_WARNING+'<button>取消预约</button>'+SKU_BUY,('ambiguous',)),
        (SKU_WARNING+SKU_BUY.replace('立即购买','立即购买并支付'),('handoff','blocked','ambiguous')),
        (SKU_WARNING.replace('将会被取消','将被取消')+SKU_BUY,('ambiguous',)),
        (SKU_WARNING.replace('warn-tips','tips')+SKU_BUY,('ambiguous',)),
        ('<div role="button">'+SKU_WARNING+'</div>'+SKU_BUY,('ambiguous',))):
        assert c.evaluate(tab,'demoBox.innerHTML='+json.dumps(base+suffix)+';true') is True
        result=job.od.js(tab,'sku')
        assert result in expected,(result,expected)
        assert c.evaluate(tab,'window.testClicks===0 && !window.__cp33Chosen') is True
    assert c.evaluate(tab,'demoBox.innerHTML='+json.dumps(base+SKU_WARNING+SKU_BUY)+';true') is True
    c.evaluate(tab,"""demoBox.insertAdjacentHTML('afterend','<div class="van-toast">库存不足</div>')""")
    assert job.od.js(tab,'sku')=='soldOut'
    assert c.evaluate(tab,'window.testClicks===0 && !window.__cp33Chosen') is True
    c.evaluate(tab,"""(()=>{
      const toast=document.querySelector('.van-toast');
      toast.className='van-popup van-popup--center van-toast van-toast--text van-fade-leave-active';
      toast.setAttribute('role','dialog');toast.innerText='商品库存不足';
    })()""")
    assert job.xread()['kind']=='stockNotice'
    assert job.od.js(tab,'review')=='soldOut'  # A user-opened picker is never ours.
    c.evaluate(tab,"window.__cp33Opened=true")
    for stage in ('sku','review'):
        assert job.od.js(tab,stage)=='stockRejected'
        snap=job.xread()
        assert (snap['state'],snap['day'],snap['kind'])==('panel','unavailable','stockRejected')
    assert job.od.js(tab,'submit')!='stockRejected'
    c.evaluate(tab,"document.querySelector('.van-toast').innerText='请完成验证'")
    assert job.od.js(tab,'review')=='blocked'
    assert c.evaluate(tab,'window.testClicks===0 && !window.__cp33Chosen') is True
    c.evaluate(tab,"document.querySelector('.van-toast').remove()")
    assert job.xread()['kind']=='stockRejected'
    c.evaluate(tab,"delete window.__cp33Opened;delete window.__cp33StockRejected;demoBox.remove()")
    assert c.evaluate(tab,"window.testClicks")==0
    assert job.xread()['state']=='entry'
    return True

def check_viewer_guards(c,job):
    """Probe synthetic cards only. No changes to the selected viewer or order tabs."""
    assert isinstance(c,LocalOnly) and job.od.day==26
    tab=c.new_tab(w.URL['guideRoute'])
    assert c.local_url(tab)==w.URL['guideRoute'].replace(ORIGIN,c.here,1)
    def show(html):
        assert c.evaluate(tab,"document.getElementById('app').innerHTML="+json.dumps(html)+";true") is True
    name='<div class="item-line">观演人：测试甲</div>'
    card='<div class="item-line">身份证：11*************22</div>'
    assert name+card in GUIDE
    expected=job.od.reference
    assert w.order.valid_ref(expected)
    c.evaluate(tab,"window.guardClicks=0;document.addEventListener('click',()=>window.guardClicks++,true)")
    for html in (GUIDE,GUIDE.replace('：',':'),GUIDE.replace(name+card,card+name).replace('：',' '),
                 GUIDE+'<div hidden>'+GUIDE+'</div>'):
        show(html)
        assert job.od.js(tab,'reference')==expected
    for html,result in (
        ('<div class="presets-viewer"></div>','loading'),
        (GUIDE.replace('已预选',''),'loading'),
        (GUIDE.replace(card,''),'loading'),
        (GUIDE.replace('测试甲',''),'loading'),
        (GUIDE.replace('已预选','未预选'),'viewerUnset'),
        (GUIDE+GUIDE,'viewerMultiple'),
        (GUIDE.replace(card,card+name+card),'viewerMultiple'),
        (GUIDE.replace('观演人：','观演人错误：'),'viewerFormat'),
        (GUIDE.replace('观演人：','观演人'),'viewerFormat'),
        (GUIDE.replace('测试甲','测*甲'),'viewerFormat'),
        (GUIDE.replace('11*************22','1***************2'),'viewerFormat'),
        (GUIDE.replace('身份证','护照'),'viewerFormat'),
        (GUIDE.replace(card,'</div><div class="spec-info">'+card),'viewerFormat')):
        show(html)
        assert job.od.js(tab,'reference')==result,result
    show(GUIDE.replace(card,''))
    c.evaluate(tab,"setTimeout(()=>{document.getElementById('app').innerHTML="+json.dumps(GUIDE)+"},100);true")
    assert job.od.js(tab,'reference',wait=4)==expected
    show(GUIDE.replace('测试甲','测试·甲'))
    dotted=job.od.js(tab,'reference')
    assert w.order.valid_ref(dotted) and dotted!=expected
    c.evaluate(tab,"history.replaceState(null,'','/order-confirm');document.title='确认订单'")
    show(CONFIRM.replace('测试甲','测试·甲')+SUBMIT)
    assert job.od.js(tab,'review')=='viewer'
    with patch.object(job.od,'reference',dotted):
        assert job.od.js(tab,'review')=='verified'
    assert c.evaluate(tab,'window.guardClicks')==0
    return True

def check_order_guards(c,job):
    """Only a fresh localhost fixture, after the original end-to-end assertions."""
    assert isinstance(c,LocalOnly) and job.od.day==26
    tab=c.new_tab(w.URL['xm'])
    assert c.local_url(tab)==c.here+'/good-detail/279514'
    def show(html):
        c.evaluate(tab,"document.getElementById('app').innerHTML="+json.dumps(html))
    c.evaluate(tab,"""history.replaceState(null,'','/order-confirm');document.title='确认订单';
        window.guardClicks=0;document.addEventListener('click',()=>window.guardClicks++,true)""")
    show(CONFIRM+SUBMIT)
    assert job.od.js(tab,'review')=='verified'
    for html in (CONFIRM+'<button><span>提交订单</span><span>并付款</span></button>',
                 CONFIRM+'<button aria-label="立即支付">提交订单</button>',
                 CONFIRM+'<form action="/payment">'+SUBMIT+'</form>',
                 CONFIRM+'<div class="btn"><span class="submit-btn">提交订单</span><span>并支付</span></div>',
                 CONFIRM.replace('普通票','专场票')+SUBMIT,
                 CONFIRM.replace('普通票','')+SUBMIT):
        show(html)
        assert job.od.js(tab,'submit') in ('blocked','handoff','mismatch')
    assert c.evaluate(tab,'window.guardClicks')==0
    c.evaluate(tab,"history.replaceState(null,'','/order-list')")
    for html in (PENDING.replace('普通票','专场票'),PENDING.replace('普通票',''),
                 '<div>2026上海动漫文化博览会 12月26日普通票</div><div>其他商品 待付款 ¥108 ×1</div>'):
        show(LIST%html)
        assert job.od.js(tab,'receipt')=='existing'
    return True

def run(day, kind="auto"):
    if not __debug__:raise RuntimeError("Self-test requires assertions")
    with ThreadingHTTPServer(('127.0.0.1',0),Pages) as srv,TrialDirectory(prefix='CP33-sim-') as d,ExitStack() as stack:
        srv.submitted=False
        srv.day=day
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
            if stage=='review':
                assert c.evaluate(tabs['xm'],'window.stats')==dict(entry=1,day=1,confirm=1,submit=0,pay=0)
            if stage=='submitted':
                assert c.evaluate(tabs['xm'],'window.stats.submit')==1
                srv.submitted=True
        for obj,key,value in [(w.order,'LOCK',Path(d)/'only-once'),(w,'STOP',Path(d)/'stop'),(w,'OLD',Path(d)/'legacy'),
            (w,'END',time.time()+75),(w,'update',update),(w,'log',print),
            (w,'XJS',w.XJS.replace(ORIGIN,c.here)),(w,'ACK_NOTICE',w.ACK_NOTICE.replace(ORIGIN,c.here)),
            (w.order,'JS',w.order.JS.replace(ORIGIN,c.here))]:
            stack.enter_context(patch.object(obj,key,value))
        popup=stack.enter_context(patch.object(w,'popup',return_value=True))
        gate=Event()
        job=w.Live(c,tabs,True,Path(d)/'test.sqlite',authorization=gate)
        stack.callback(job.db.close)
        job.ordercheck(refresh=False)
        job.xmstep()
        job.save()
        assert job.state['setup_step']=='ready' and not job.enabled()
        assert c.evaluate(tabs['xm'],'window.stats.entry')==0 and not w.order.LOCK.exists()
        assert c.evaluate(tabs['xm'],'window.notices')==0
        if day==27:
            # Unknown prompts and consent text must never share the informational handler.
            tab=tabs['xm']
            assert job.xread()['state']=='notice'
            attempt_notice=w.ACK_NOTICE.replace('__CP33_STAMP__',str(job.x_old))
            c.evaluate(tab,"document.querySelector('.confirm-btn').innerText='同意并支付'")
            assert c.evaluate(tab,attempt_notice)['state']=='blocked'
            c.evaluate(tab,"document.querySelector('.confirm-btn').innerText='知道了'")
            assert c.evaluate(tab,w.ACK_NOTICE.replace('__CP33_STAMP__','0'))['state']=='blocked'
            assert c.evaluate(tab,'window.notices')==0
        styles=check_product_styles(c,tabs['xm'],job) if day==26 else None
        gate.set()
        if day==27:
            job.xmstep()
            assert c.evaluate(tab,'window.notices')==1
            assert c.evaluate(tab,'window.stats.entry')==0
            assert c.evaluate(tab,attempt_notice)['state']!='acknowledged'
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
        assert f'day={day}' in w.order.LOCK.read_text(encoding='utf8')
        counts=c.evaluate(tabs['xm'],'window.stats')
        assert counts==dict(entry=1,day=1,confirm=1,submit=1,pay=0)
        assert srv.reads==4 and job.confirmed=='pending'
        assert not job.acquire(dict(state='entry',kind='buy',idle=True,preset=True,hidden=True,stamp=4))
        viewers=check_viewer_guards(c,job) if day==26 else None
        guards=check_order_guards(c,job) if day==26 else None
        result=dict(mode='本地模拟，不代表真实订单',available=[26,27] if day==26 else [27],chosen_day=day,time=w.stamp(),steps=steps,waiting_cycles=waits,
          receipt=['empty','empty','pending','pending'],counts=counts,urgent_reminder=True,reading_continues=True,order_guards=guards,
          clicks_before_approval=0,stock_styles=styles,viewer_guards=viewers,informational_notice=c.evaluate(tabs['xm'],'window.notices'))
    print(json.dumps(result,ensure_ascii=False))
    return result

if __name__=='__main__':
    for day in (26,27):run(day)

