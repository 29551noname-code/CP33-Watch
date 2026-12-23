"""Production extraction on a dedicated blank tab with synthetic, public-only ticket text."""
import time,json
from background import Browser, TrialDirectory
import watch as w

TEST=r"""(async()=>{
if(location.href!=='about:blank'||!document.hidden)throw Error('requires own hidden blank');
const read=(location,key,performance=window.performance,document=window.document)=>(__SOURCE__)(key);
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
// Only a settled, exact zero-result notice is an empty feed. Model the
// navigation clock locally so these checks never wait for a live page.
const emptyNotices='<div class="right-box" id="notice-box"><h1 class="title">活动公告<span class="num">(0)</span><a class=""></a></h1>'+
 '<ul id="notice-list" class="right-box-cont"><p class="none">暂无公告</p></ul><ul id="notice-tab-dian"></ul></div>';
const hiddenZero=emptyNotices.replace('class="num"','class="num" style="display:none"');
const notice='<li class="notice-li"><a class="n-title" href="https://www.allcpp.cn/w/1234.do">购票通知</a></li>';
const feedRead=(html,{url=feed,title='COMICUP 33',ms=4000,http=200,state='complete'}={})=>{
 document.body.innerHTML='<h2>'+title+'</h2>'+html;
 const timing={timeOrigin:1234,now:()=>ms,getEntriesByType:()=>[{responseStatus:http}]};
 const doc={readyState:state,body:document.body,hidden:document.hidden,
  querySelector:s=>document.querySelector(s),querySelectorAll:s=>document.querySelectorAll(s)};
 return read(new URL(url),'feed',timing,doc);
};
for(const [name,html,opts,ok] of [
 ['settled',emptyNotices,{},true],['at threshold',emptyNotices,{ms:3000},true],
 ['zero badge hidden',hiddenZero,{},true],
 ['hidden nonzero badge',hiddenZero.replace('(0)','(1)')],
 ['hidden badge and hidden empty state',hiddenZero.replace('<p ','<p style="display:none" ')],
 ['hidden badge and invisible title',hiddenZero.replace('<h1 ','<h1 style="opacity:0" ')],
 ['extra hidden badge',hiddenZero.replace('</span>','</span><span class="num" hidden>(0)</span>')],
 ['badge missing',hiddenZero.replace('<span class="num" style="display:none">(0)</span>','')],
 ['transparent badge',hiddenZero.replace('display:none','opacity:0')],
 ['too early',emptyNotices,{ms:2999}],['unloaded',emptyNotices,{state:'interactive'}],
 ['failed request',emptyNotices,{http:500}],['no response status',emptyNotices,{http:0}],
 ['wrong event',emptyNotices,{url:feed.replace('7454','7455')}],
 ['wrong title',emptyNotices,{title:'COMICUP 331'}],['wrong path',emptyNotices,{url:feed.replace('event.do','other.do')}],
 ['wrong host',emptyNotices,{url:feed.replace('www.','other.')}],
 ['skeleton',emptyNotices.replace('<p class="none">暂无公告</p>','')],
 ['unknown count',emptyNotices.replace('(0)','')],['nonzero',emptyNotices.replace('(0)','(1)')],
 ['busy',emptyNotices.replace('id="notice-box"','id="notice-box" aria-busy="true"')],
 ['hidden',emptyNotices.replace('<p ','<p style="visibility:hidden" ')],
 ['unrelated','<section class="recommend">'+emptyNotices+'</section>'],
 ['unrecognized',emptyNotices.replace('暂无公告','暂无信息')],['duplicate',emptyNotices+emptyNotices],
 ['malformed notice',emptyNotices.replace('</p>','</p>'+notice.replace('1234.do','other.do'))],
 ['challenge',emptyNotices+'请完成验证']
]){
 const r=feedRead(html,opts);
 check('feed',name,r,!r.stocks&&!r.stock&&(ok?(!r.error&&r.empty===true&&r.list?.length===0):(!r.empty&&!r.list)));
}
const justArrived=feedRead(emptyNotices.replace('</p>','</p>'+notice),{ms:300});
check('feed','notice wins',justArrived,!justArrived.empty&&justArrived.list?.[0][0]==='/w/1234.do');

// A descriptive price provides no availability. Only scoped ticket rows do.
const admission='<p>③单日普通票=108元</p>';
const bundle='<p>④单日普通票-周边套装票A=156元 含价值108元的普通票一张</p>';
const policy='<p>每个ID限购4张，同一天同个身份证信息限购1张。购票特典：任选不重复的2张同人无料</p>';
const detail=(text)=>'<section><h3 class="event-desc-title">门票详情</h3>'+text+'</section>';
const cppRead=(html,{url=pages.cpp,title='COMICUP 33 2026-12-26',app=true}={})=>{
 document.body.innerHTML='<h2>'+title+'</h2>'+html+(app?'<p>不支持网页购票，请前往CPP手机应用</p>':'');
 return read(new URL(url),'cpp');
};
for(const [name,html,opts,ok] of [
 ['single with bundles',detail(admission+policy+bundle),{},true],
 ['line breaks',detail('③ 单日普通票 = 108 元<br>限购4张'),{app:false},true],
 ['bundle alone',detail(bundle)],['wrong price',detail(admission.replace('108','118')+bundle)],
 ['duplicate',detail(admission+admission)],['conflict',detail(admission+admission.replace('108','118'))],
 ['ambiguous heading',detail(admission)+detail(bundle)],['different heading',detail(admission).replace('门票详情','周边详情')],
 ['outside scope',admission+detail(policy+bundle)],['recommendation','<section class="recommend">'+detail(admission)+'</section>'],
 ['hidden price',detail('<div hidden>'+admission+'</div>'+bundle)],['extra text',detail('③单日普通票=108元起')],
 ['transparent fee',detail('<div style="opacity:0">'+admission+'</div>'+bundle)],
 ['aria hidden fee',detail('<section aria-hidden="true">'+admission+'</section>')],
 ['nested recommendation',detail(policy+'<section class="RecommendList">'+admission+'</section>')],
 ['fee comes after another heading',detail(policy+'<h3>关联商品</h3>'+admission)],
 ['inline formatting',detail('<p>③单日普通票＝<b>108</b>元</p>'),{},true],
 ['ignore unrelated fee',detail(admission+'<div class="recommend">'+admission.replace('108','118')+'</div>'),{},true],
 ['other event',detail(admission),{url:pages.cpp.replace('7454','7455')}],
 ['repeated event',detail(admission),{url:pages.cpp+'&event=7454'}],
 ['other project',detail(admission),{title:'COMICUP 330 2026-12-27'}],
 ['wrong date',detail(admission),{title:'COMICUP 33 2025-12-26'}]
]){
 const r=cppRead(html,opts);
 check('cpp',name,r,!r.stock&&!r.stocks?.length&&(ok?r.ticketPriceFen===10800&&r.label===(opts.app===false?'changed':'app'):!('ticketPriceFen' in r)));
}
const withStock=cppRead(detail(admission+bundle)+row('27'));
check('cpp','actual row retained',withStock,withStock.ticketPriceFen===10800&&withStock.stocks?.length===1&&withStock.stocks[0].date==='2026-12-27');

// Keep the CP33 schedule separate from the PASS card, even when the latter is sold out.
const soldPass=pass.replace('热卖中','已售罄');
const busyMessage='<div class="empty-template_description_x">系统繁忙，请稍后再试</div>';
const tripTitle='2026上海动漫文化博览会 CP33';
for(const [name,slots,ok,url=pages.trip,title=tripTitle] of [
 ['verified even if service fails',soldPass+schedule,true],
 ['PASS only',soldPass],['CP33 duplicated',schedule+schedule],
 ['wrong dates',schedule.replace('12.27','12.28')],['invalid day',schedule.replace('12.27','12.270')],
 ['unrelated',recommendation('trip',schedule)],['hidden',schedule.replace('<div','<div hidden')],
 ['mixed card',schedule.replace('</div>',' 动漫PASS卡 已售罄</div>')],
 ['different event',schedule,false,pages.trip+'1'],['wrong title',schedule,false,pages.trip,tripTitle+'0']
]){
 document.title=title;
 document.body.innerHTML=slots+appButton+row('26')+busyMessage;
 const r=read(new URL(url),'trip');
 check('trip',name,r,r.error==='service'&&!r.stock&&!('stocks' in r)&&
  (ok?r.scheduleVerified===true:!('scheduleVerified' in r)));
}
document.title=tripTitle;
document.body.innerHTML=soldPass.replace('</div>',row('26','已售罄')+'</div>')+schedule+appButton;
const noPass=read(new URL(pages.trip),'trip');
check('trip','PASS status never leaks',noPass,!noPass.error&&noPass.stocks?.length===0);
for(const [name,html,expected] of [
 ['PASS sibling section','<section><h2>上海·大世界动漫PASS卡</h2>'+row()+'</section>',0],
 ['sibling performance','<section>'+pass+'<div class="ticket-list">'+row()+'</div></section>',0],
 ['other event id','<div data-poi-id="8765">'+row()+'</div>',0],
 ['other event title','<div><div class="eventTitle">上海冬季音乐会</div>'+row()+'</div>',0],
 ['other show heading','<section><h3>其他演出</h3>'+row()+'</section>',0],
 ['mixed events',row()+'<article aria-label="其他活动">'+row('27')+'</article>',1],
 ['legitimate title','<section><div class="eventTitle">上海 CP33</div>'+row()+'</section>',1],
 ['plain list','<section><h3>票档</h3><div class="ticket-list">'+row()+'</div></section>',1],
 ['hidden PASS sibling','<section><h2 hidden>动漫PASS卡</h2>'+row()+'</section>',1]
]){
 document.body.innerHTML=schedule+html+appButton;
 const r=read(new URL(pages.trip),'trip');
 check('trip',name,r,!r.error&&r.stocks?.length===expected&&(!expected||r.stocks[0].date==='2026-12-26'));
}
for(const [name,markup,blocked] of [
 ['long description then challenge','<p>请完成验证</p>',true],
 ['challenge split across spans','<p>请完成<span>安全验证</span></p>',true],
 ['verification iframe','<iframe style="width:50px;height:20px" class="geetest_box"></iframe>',true],
 ['transparent notice','<p style="opacity:0">请完成验证</p>',false],
 ['unrelated comment','<div class="comment-list">请完成验证</div>',false]
]){
 document.body.innerHTML=entry('trip',row())+'<p>'+'活动说明'.repeat(100)+'</p>'+markup;
 const r=read(new URL(pages.trip),'trip');
 check('trip',name,r,blocked?r.error==='challenge'&&!r.stocks:!r.error&&r.stocks?.length===1);
}
return {n,failed};
})()"""
def run(kind='auto'):
    with TrialDirectory(prefix='CP33-dom-') as trial:
        c=Browser('http://127.0.0.1:1/',kind,trial=trial)
        try:
            assert w.verify(c.health())
            t=c._create('about:blank',True)
            assert t
            for _ in range(25):
                if (c.info(t) or {}).get('url')=='about:blank' and c.evaluate(t,'document.hidden && !document.hasFocus()'):break
                time.sleep(.1)
            else:raise AssertionError('Offline test tab did not become hidden')
            r=c.evaluate(t,TEST.replace('__SOURCE__',w.SOURCES),timeout=6)
            print(json.dumps(r,ensure_ascii=False))
            assert r and r['n']==172 and r['failed']==[]
            if (c.info(t) or {}).get('url')=='about:blank' and c.evaluate(t,'document.hidden && !document.hasFocus()'):
                c.close_tab(t)
                time.sleep(.6)
                assert not any(row.get('targetId')==t for row in c.targets())
        finally:
            c.dispose()

if __name__=='__main__':
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else 'auto')

