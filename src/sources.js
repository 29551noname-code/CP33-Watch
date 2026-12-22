(key=>{
 const visible=e=>{
  if(!e.getClientRects().length||e.closest('[hidden],[aria-hidden=true]'))return false;
  for(let p=e;p;p=p.parentElement){
   const css=getComputedStyle(p);
   if(css.display==='none'||css.visibility!=='visible'||Number(css.opacity)===0)return false;
  }
  return true;
 };
 const q=(s)=>[...document.querySelectorAll(s)].filter(visible);
 const one=s=>q(s).length===1?q(s)[0]:undefined;
 const txt=e=>e?.innerText?.replace(/\s/g,'')||'';
 const body=document.body?.innerText||'';
 const base={stamp:Math.floor(performance.timeOrigin),age:performance.now()/1000,hidden:document.hidden,
   idle:!document.querySelector('input:focus,textarea:focus,[contenteditable=true]:focus')&&!q('[role=dialog],.van-overlay,.van-popup--bottom,.layui-layer').length};
 if(!document.hidden||!base.idle)return {...base,error:'busy'};
 const http=performance.getEntriesByType('navigation')[0]?.responseStatus;
 if([401,403,412,429].includes(http)||q('iframe[src*=captcha],[class*=captcha]').length||/操作频繁|请求过于频繁|需要安全验证|请完成验证|访问频繁/.test(body.slice(0,320)))return {...base,error:'challenge'};
 const unrelated='.store-module,.store-goods-list,.store-goods-item,[class*=ActivityCard],[class*=Recommend],[class*=recommend],[class*=RelatedGoods],[class*=guess-like],[class*=related-goods],[class*=comment-list]';
 if(http>=500||q('[class*=empty-template_description],.error-msg,.error-message,[role=alert]').some(e=>
   !e.closest(unrelated)&&/系统繁忙|网络异常|加载失败|服务异常|请求失败|服务繁忙/.test(txt(e))))return {...base,error:'service'};
 const inert='[disabled],[aria-disabled=true],[inert],.disabled,.is-disabled,.gray,.grey,.sold-out,.soldout,.out-stock,.no-stock,.no_store';
 // A generic "buy" button, app handoff, news, and a range spanning both days
 // cannot establish stock. Read only a unique, visible, scoped ticket row.
 function stock(day){
  const candidates=q('li,tr,article,[role=option],[data-ticket-id],[class*=ticket-item],[class*=ticketItem],[class*=ticket_item],[class*=sku-item],[class*=skuItem],[class*=sku_item],[class*=price-item],[class*=priceItem],[class*=price_item],[class*=ticket-card]');
  const matching=candidates.filter(e=>{
   if(e.closest(unrelated))return false;
   if(e.closest('[class*=PerformanceSchedule_scroll_item_box]')&&!txt(e.closest('[class*=PerformanceSchedule_scroll_item_box]')).includes('CP33'))return false;
   if(e.matches('article,li,tr')&&!e.closest('[data-ticket-id],[class*=ticket],[class*=Ticket],[class*=sku],[class*=price],[class*=booking],[class*=Booking],[class*=schedule]'))return false;
   const s=txt(e);
   if(/PASS卡|动漫PASS|其他演出|相关推荐|猜你喜欢/i.test(s))return false;
   if(/非普通票|非售票|假票|示例|不在售|未在售|没有票/.test(s))return false;
   if(s.length>150||/预约|开抢|开售|即将|暂未|提醒|抽选|候补|停售|已结束|已下架|倒计时|暂不可|不可购买|套票|套装|双人|通票|学生票|VIP|贵宾|早鸟|儿童|优惠票|非普通票|无余票|退票|20(?!26)\d\d[./年-]/i.test(s.replace('普通票','')))return false;
   const dates=s.match(/12(?:月2[67]日|[./-]2[67](?!\d))/g)||[];
   if(dates.length!==1||!dates[0].includes(String(day))||(s.match(/普通票/g)||[]).length!==1)return false;
   if(/12(?:月2[67]日?|[./-]2[67])[~～至、—-]?(?:12[./月-]?)?2[67]日?/.test(s))return false;
   if([...s.matchAll(/day(\d+)/ig)].some(m=>Number(m[1])!==day-25))return false;
   const prices=[...s.matchAll(/[￥¥](\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)元/g)];
   return prices.length===1&&Number(prices[0][1]||prices[0][2])===108;
  });
  const rows=matching.filter(e=>!matching.some(inner=>e!==inner&&e.contains(inner)));
  if(rows.length!==1)return null;
  const row=rows[0],text=txt(row);
  const labels=[...row.querySelectorAll('*')].filter(e=>!e.children.length&&visible(e))
   .map(txt).filter(s=>/^(有票|有余票|在售|可购买|剩余[1-9]\d*张|余票[1-9]\d*张|已售罄|售罄|无票|已售完|余票0张|剩余0张)$/.test(s));
  if(labels.length!==1)return null;
  const label=labels[0],closed=/^(已售罄|售罄|无票|已售完|余票0张|剩余0张)$/.test(label);
  if(!closed&&(/无票|售罄|售完|售空|售尽|无货|缺货|抢光|不可售|未在售|余票0张|剩余0张/.test(text)||
   row.closest(inert)||row.querySelector(inert)||getComputedStyle(row).pointerEvents==='none'||
   ['::before','::after'].some(p=>/缺货|无票|售罄|售完/.test(getComputedStyle(row,p).content))))return null;
  return {date:'2026-12-'+day,tier:'普通票',fen:10800,status:closed&&!/^(已售罄|售罄|无票)$/.test(label)?'已售罄':/\d+张$/.test(label)?'有余票':label};
 }
 if(key==='feed'&&location.hostname==='www.allcpp.cn'&&location.pathname==='/allcpp/event/event.do'&&
    new URL(location.href).searchParams.getAll('event').join(',')==='7454'&&/COMICUP\s*33(?!\d)/.test(body)){
  const list=q('.notice-li .n-title').filter(e=>e.origin===location.origin&&/^\/w\/\d+\.do$/.test(e.pathname))
    .map(e=>[e.pathname,txt(e).slice(0,100)]);
  if(list.length)return {...base,list};
 }
 if(key==='cpp'&&location.hostname==='cp.allcpp.cn'&&body.includes('COMICUP 33')&&/2026-12-2[67]/.test(body)){
  const stocks=[26,27].map(stock).filter(Boolean);
  if(body.includes('不支持网页购票')&&body.includes('CPP手机应用'))return {...base,label:'app',stocks};
  if(body.includes('门票详情')||stocks.length)return {...base,label:'changed',stocks};
 }
 if(key==='trip'&&location.hostname==='m.ctrip.com'&&document.title.includes('2026上海动漫文化博览会')&&document.title.includes('CP33')){
  const dates=q('[class*=PerformanceSchedule_scroll_item_box]').filter(e=>!e.closest(unrelated)&&/^CP3312\.26[-~至～]12\.27/.test(txt(e)));
  if(dates.length!==1)return {...base,error:'read'};
  const label=txt(one('[class*=ShelfBottomButton_linerBoxText]'));
  const stocks=[26,27].map(stock).filter(Boolean);
  if(stocks.length||label)return {...base,label:label.slice(0,45),stocks};
 }
 if(key==='qgm'&&location.hostname==='web.qigumi.com'){
  const goods=txt(one('.goods-price')), price=txt(one('.goods-price .goods-pl'));
  const btn=one('.goods-action .btn-buy');
  if(goods.includes('COMICUP33')&&goods.includes('2026年12月26日27日')){
   const stocks=[26,27].map(stock).filter(Boolean);
   if(stocks.length||(btn&&txt(btn)))return {...base,label:txt(btn).slice(0,39),price,stocks,disabled:!btn||btn.matches('.disabled,[disabled],[aria-disabled=true]')||getComputedStyle(btn).pointerEvents==='none'};
  }
 }
 return {...base,error:'read'};
})
