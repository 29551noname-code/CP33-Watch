"""Production extraction on a dedicated blank tab with synthetic, public-only ticket text."""
import time,json
from background import Browser, TrialDirectory
import watch as w

TEST=r"""(()=>{
if(location.href!=='about:blank'||!document.hidden)throw Error('requires own hidden blank');
const read=(location,key)=>(__SOURCE__)(key);
const hosts={cpp:'cp.allcpp.cn',trip:'m.ctrip.com',qgm:'web.qigumi.com'};
document.title='本地模拟 2026上海动漫文化博览会 CP33';
let n=0;const failed=[];
const row=(day='26',status='有票',price='108',tier='普通票',attr='')=>
 '<div class="ticket-item" '+attr+'><span>2026年12月'+day+'日</span><span>'+tier+'</span><span>¥'+price+'</span><strong>'+status+'</strong></div>';
for(const [key,hostname] of Object.entries(hosts)){
 for(const [html,expected] of [
  ['',false],[row(),true],[row('26','在售'),true],[row('26','剩余2张'),true],[row('27'),'27'],
  [row('26','已售罄')+row('27','有票'),'27'],[row('26','即将开售'),false],
  [row('26')+row('27'),'26,27'],[row('27','有票','118'),false],[row('27','有票','108','普通票day1'),false],
  [row('28'),false],[row('27')+row('27'),false],[row('27','在售').replace('2026年','2025年'),false],
  [row('26','立即购买'),false],[row('26','有票','109'),false],[row('26','有票','108','VIP票'),false],
  [row('26','有票','108','普通票','aria-disabled="true"'),false],
  [row('26','有票','108','普通票','style="display:none"'),false],
  [row('26日27'),false],[row('26','有票')+row('26','售罄'),false],
  [row('26','有票')+row('27','售罄'),true],
  [row('26','可购买').replace('2026年','2025年'),false],
  ['<div>2026年12月26日 普通票 ¥108</div><div>有票</div>',false]
 ]){
  document.body.innerHTML='<h2>COMICUP 33 2026-12-26 门票详情</h2><div class="goods-price">COMICUP 33 2026年12月26日27日<span class="goods-pl">¥108.00</span></div><div class="goods-action"><span class="btn-buy">立即购买</span></div>'+html;
  const r=read({hostname},key);
  const good=(r.stocks||[]).filter(row=>['有票','可购买','在售','有余票'].includes(row.status)).map(row=>row.date.slice(-2)).join(',');
  if(good!==(expected===true?'26':expected||''))failed.push([key,n,r.stocks||null]);
  n++;
 }
}
// A logged-out announcement page can omit the date. Bind by event id,
// name, path and same-origin links; never turn a headline into stock.
const feed='https://www.allcpp.cn/allcpp/event/event.do?event=7454';
for(const [url,title,origin,ok] of [
 [feed,'COMICUP 33','https://www.allcpp.cn',true],
 [feed+'&event=7454','COMICUP 33','https://www.allcpp.cn',false],
 [feed.replace('7454','7455'),'COMICUP 33','https://www.allcpp.cn',false],
 [feed,'COMICUP 330','https://www.allcpp.cn',false],
 [feed,'COMICUP 33','https://example.invalid',false]
]){
 document.body.innerHTML='<h2>'+title+'</h2><div class="notice-li"><a class="n-title" href="'+origin+'/w/1234.do">购票通知</a></div>';
 const r=read(new URL(url),'feed');
 if(!!r.list!==ok||r.stocks||r.stock)failed.push(['feed',n]);
 n++;
}
return {n,failed};
})()"""
def run(kind='auto'):
    with TrialDirectory(prefix='CP33-dom-') as trial:
        c=Browser('http://127.0.0.1:1/',kind,trial=trial)
        try:
            assert w.verify(c.health())
            t=c._create('about:blank',True)
            assert t and (c.info(t) or {}).get('url')=='about:blank' and c.evaluate(t,'document.hidden')
            r=c.evaluate(t,TEST.replace('__SOURCE__',w.SOURCES),timeout=6)
            print(json.dumps(r,ensure_ascii=False))
            assert r and r['n']==74 and r['failed']==[]
            if (c.info(t) or {}).get('url')=='about:blank' and c.evaluate(t,'document.hidden && !document.hasFocus()'):
                c.close_tab(t)
                time.sleep(.6)
                assert not any(row.get('targetId')==t for row in c.targets())
        finally:
            c.dispose()

if __name__=='__main__':
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else 'auto')

