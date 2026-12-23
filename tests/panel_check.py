"""Offline dashboard smoke test with a local stream and an isolated browser profile."""
import json,time,sys
import stream,bulletin
from background import TrialDirectory,Browser
from paths import VERSION
def run(kind):
    server=stream.start(0)
    try:
        url=f'http://127.0.0.1:{server.server_port}/'
        with TrialDirectory(prefix='cp33-panel-test-') as folder:
            b=Browser(url,kind,trial=folder)
            try:
                h=b.home
                def ev(s):
                    assert b.info(h)['url']==url
                    return b.evaluate(h,s,timeout=4)
                for _ in range(50):
                    if ev("document.readyState==='complete' && typeof window.cp33Update==='function'"):break
                    time.sleep(.1)
                else:raise ValueError('panel failed to initialize')
                data=dict(epoch=time.time(),time='12-23 18:13:00',pid=999,phase='监测中',version=VERSION,sources={'returns':{'text':'演示回流说明','state':'limited'},'wechat':{'text':'演示微信入口','state':'limited'}}, next={},days=[26,27],orders='演示',automatic='模拟',update_version='1.0.6')
                stream.publish(data)
                for _ in range(40):
                    if ev("document.querySelector('#id').innerText.includes('999')"):break
                    time.sleep(.1)
                else:raise ValueError('status unavailable')
                assert ev("document.querySelectorAll('#rows>.row').length")==9
                assert ev("!document.querySelector('#upgrade').hidden && document.querySelector('#source-returns .detail').innerText==='演示回流说明'")
                for state in ('sku','review','checking','pending','review-needed',''):
                    data['epoch']=time.time()
                    data['checkout']=state
                    assert ev("window.cp33Update("+json.dumps(data)+");document.querySelector('#upgrade').hidden") is bool(state)
                assert ev("document.querySelector('#dismiss').click();document.querySelector('#upgrade').hidden")
                for width in (1050,360):
                    b.pipe.call('Emulation.setDeviceMetricsOverride',{'width':width,'height':850,'deviceScaleFactor':1,'mobile':False},session=b._attach(h))
                    test=ev("""(()=>{const result={};for(const t of document.querySelectorAll('.picks button')){
                        t.click();const cards=document.querySelectorAll('.phoneDetail:not([hidden])');const d=cards[0];
                        if(cards.length!==1||!d||t.getAttribute('aria-expanded')!=='true'||d.id!==t.getAttribute('aria-controls'))return 'open';
                        const img=d.querySelector('img'),a=d.querySelector('a[data-official]');
                        if(!img.complete||!img.naturalWidth||img.offsetWidth<132||document.documentElement.scrollWidth>innerWidth+1)return ['layout',d.id,img.offsetWidth,img.naturalWidth,document.documentElement.scrollWidth,innerWidth];
                        result[a.dataset.official]=a.href;
                        d.querySelector('.fold').click();
                        if(!d.hidden||t.getAttribute('aria-expanded')!=='false')return 'close';
                    }return result;})()""")
                    keys=dict(cpp='CPP',b='会员购',xm='小芒',qgm='奇谷米',ali='支付宝',trip='携程')
                    assert test=={k:'https://'+bulletin._CHANNELS[v] for k,v in keys.items()},(width,test)
                    print(kind,width,len(test),'cards, update and order guards OK')
            finally:b.dispose()
    finally:
        server.shutdown()
        server.server_close()
if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else 'auto')
