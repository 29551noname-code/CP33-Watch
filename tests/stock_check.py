"""Production extraction on a dedicated blank tab with synthetic, public-only ticket text."""
import time,json
from background import Browser, TrialDirectory
import watch as w

TEST=r"""(async()=>{
if(location.href!=='about:blank'||!document.hidden)throw Error('requires own hidden blank');
const read=(location,key)=>(__SOURCE__)(key);
const pages={
 cpp:'https://cp.allcpp.cn/ticket/detail?event=7454',
 trip:'https://m.ctrip.com/webapp/trip-events/detail/v2/159309042',
 qgm:'https://web.qigumi.com/share/goodsDetails?goods_id=300083295'
};
const pass='<div class="PerformanceSchedule_scroll_item_box_x">动漫PASS卡12.17-12.31热卖中</div>';
const schedule='<div class="PerformanceSchedule_scroll_item_box_x">CP3312.26-12.27</div>';
const appButton='<div class="ShelfBottomButton_linerBoxText_x">立即前往APP购票</div>';
document.title='本地模拟 2026上海动漫文化博览会 CP33';
let n=0;const failed=[];
const row=(day='26',status='有票',price='108',tier='普通票',attr='')=>
 '<div class="ticket-item" '+attr+'><span>2026年12月'+day+'日</span><span>'+tier+'</span><span>¥'+price+'</span><strong>'+status+'</strong></div>';
for(const [key,url] of Object.entries(pages)){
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
  document.body.innerHTML='<h2>COMICUP 33 2026-12-26 门票详情</h2>'+(key==='trip'?schedule+appButton:'')+
   '<div class="goods-price">COMICUP 33 2026年12月26日27日<span class="goods-pl">¥108.00</span></div><div class="goods-action"><span class="btn-buy">立即购买</span></div>'+html;
  const r=read(new URL(url),key);
  const good=(r.stocks||[]).filter(row=>['有票','可购买','在售','有余票'].includes(row.status)).map(row=>row.date.slice(-2)).join(',');
  if(good!==(expected===true?'26':expected||''))failed.push([key,n,r.stocks||null]);
  n++;
 }
}
// Synthetic versions of the two public entry pages. Match the full set of
// dated rows, including sold-out rows, independently of the generic button.
const entry=(key,rows='',extra='')=>{
 const list='<div class="ticket-list">'+rows+'</div>';
 if(key==='trip')return pass+schedule+list+extra+appButton;
 return '<div class="goods-price"><div class="goods-titles-text">COMICUP 33 2026年12月26日27日</div>'+
  '<span class="goods-pl">¥108.00</span></div>'+list+extra+
  '<div class="goods-action"><button class="btn-buy">立即购买</button></div>';
};
const recommendation=(key,html)=>key==='trip'
 ?'<div class="ActivityCard_content_info_x">'+html+'</div>'
 :'<div class="store-module"><div class="store-goods-item">'+html+'</div></div>';
const check=(key,name,r,ok)=>{
 if(!ok)failed.push([key,name,r.error||null,r.label||null,r.stocks||null]);
 n++;
};
for(const key of ['trip','qgm']){
 document.title=key==='trip'?'2026上海动漫文化博览会 CP33':'奇谷米';
 const probe=()=>read(new URL(pages[key]),key);
 const expect=(name,expected)=>{
  const r=probe(),rows=r.stocks;
  const valid=!r.error&&!r.stock&&Array.isArray(rows)&&rows.length===expected.length&&
   expected.every(([day,status])=>rows.some(s=>s.date==='2026-12-'+day&&s.tier==='普通票'&&s.fen===10800&&s.status===status));
  check(key,name,r,valid);
 };
 document.body.innerHTML=entry(key);
 const plain=probe();
 check(key,'entry only',plain,!plain.error&&!plain.stock&&plain.stocks?.length===0&&
  (key==='trip'?plain.label==='立即前往APP购票':
   plain.label==='立即购买'&&plain.price==='¥108.00'&&plain.disabled===false));
 const rec=recommendation(key,row());
 for(const [name,rows,extra,expected] of [
  ['recommendation only','',rec,[]],
  ['recommended duplicate',row('26','已售罄')+row('27'),rec,[[26,'已售罄'],[27,'有票']]],
  ['transparent ancestor','<section style="opacity:0">'+row()+'</section>','',[]],
  ['out of stock',row().replace('ticket-item','ticket-item out-stock'),'',[]],
  ['disabled ancestor','<section aria-disabled="true">'+row()+'</section>','',[]],
  ['conflicting day',row()+row('26','无票')+row('27'),'',[[27,'有票']]],
  ['both sold out',row('26','已售罄')+row('27','售罄'),'',[[26,'已售罄'],[27,'售罄']]]
 ]){
  document.body.innerHTML=entry(key,rows,extra);
  expect(name,expected);
 }
 document.body.innerHTML=entry(key);
 expect('before render',[]);
 // A microtask keeps this deterministic on throttled background tabs.
 await Promise.resolve().then(()=>{document.querySelector('.ticket-list').innerHTML=row('27')});
 expect('after render',[[27,'有票']]);
 if(key==='trip'){
  document.body.innerHTML=entry(key,row(),'<div class="empty-template_description_x">系统繁忙，请稍后再试</div>');
  const busy=probe();
  check(key,'service failure',busy,busy.error==='service'&&!busy.stock&&!busy.stocks?.length);
  document.body.innerHTML=pass+row()+appButton;
  const unrelated=probe();
  check(key,'PASS only',unrelated,!unrelated.stock&&!unrelated.stocks?.length);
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
            assert r and r['n']==96 and r['failed']==[]
            if (c.info(t) or {}).get('url')=='about:blank' and c.evaluate(t,'document.hidden && !document.hasFocus()'):
                c.close_tab(t)
                time.sleep(.6)
                assert not any(row.get('targetId')==t for row in c.targets())
        finally:
            c.dispose()

if __name__=='__main__':
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else 'auto')

