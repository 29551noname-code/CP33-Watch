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
 const unrelated='.store-module,.store-goods-list,.store-goods-item,[class*=ActivityCard i],[class*=recommend i],[class*=RelatedGoods i],[class*=guess-like i],[class*=related-goods i],[class*=comment-list i],[class*=otherActivity i],[class*=other-show i],[class*=similarShow i]';
 // Preserve block and <br> boundaries without including transparency-hidden
 // content, recommendations or text from the next CPP description section.
 function lines(start,section=false){
  const parts=[];
  let done=false;
  const visit=n=>{
   if(n.nodeType===3){parts.push(n.nodeValue);return;}
   if(n.nodeType!==1||n.matches(unrelated+',script,style,template,noscript,aside,footer,nav')||!visible(n))return;
   if(section&&n.matches('h1,h2,h3,[role=heading]')){done=true;return;}
   const block=n.tagName==='BR'||!getComputedStyle(n).display.startsWith('inline');
   if(block)parts.push('\n');
   for(let child=n.firstChild;child&&!done;child=child.nextSibling)visit(child);
   if(block)parts.push('\n');
  };
  for(let n=start;n&&!done;n=n.nextSibling)visit(n);
  return parts.join('').split(/\r?\n/).map(s=>s.replace(/\s/g,''));
 }
 const challenge=/操作频繁|请求过于频繁|需要安全验证|请完成(?:安全|滑动)?验证|访问(?:过于)?频繁|请拖动滑块/;
 if([401,403,412,429].includes(http)||q('iframe[src*=captcha i],iframe[src*=geetest i],[class*=captcha i],[class*=geetest i],[id*=captcha i],.verify-dialog').length||
    (challenge.test(body.replace(/\s/g,''))&&challenge.test(lines(document.body.firstChild).join(''))))return {...base,error:'challenge'};
 const trip=key==='trip'&&location.origin==='https://m.ctrip.com'&&location.pathname==='/webapp/trip-events/detail/v2/159309042'&&
  document.title.includes('2026上海动漫文化博览会')&&/CP33(?!\d)/.test(document.title);
 // The schedule can survive a booking-service failure. Never return ticket rows on an error.
 const schedule='[class*=PerformanceSchedule_scroll_item_box]';
 const dates=trip?q(schedule).filter(e=>!e.closest(unrelated)&&/^CP33/.test(txt(e))):[];
 const scheduleVerified=dates.length===1&&/^CP3312\.26[-~至～]12\.27(?![\d.])/.test(txt(dates[0]))&&!/PASS卡|动漫PASS/i.test(txt(dates[0]));
 if(http>=500||q('[class*=empty-template_description],.error-msg,.error-message,[role=alert]').some(e=>
   !e.closest(unrelated)&&/系统繁忙|网络异常|加载失败|服务异常|请求失败|服务繁忙/.test(txt(e))))
  return {...base,error:'service',...(scheduleVerified?{scheduleVerified:true}:{})};
 const inert='[disabled],[aria-disabled=true],[inert],.disabled,.is-disabled,.gray,.grey,.sold-out,.soldout,.out-stock,.no-stock,.no_store';
 // Ctrip often shows another event (e.g. the PASS card) next to CP33.
 // A ticket can be in a sibling list, so do not require it inside the date label.
 function otherEvent(row){
  const slot=row.closest(schedule);
  if(slot&&slot!==dates[0])return true;
  const foreign=/动漫PASS|PASS卡|其他演出|其他活动|相似活动|相关推荐|猜你喜欢|(?:COMICUP|CP)(?!33(?!\d))\d+/i;
  for(let group=row.parentElement;group&&group!==document.body;group=group.parentElement){
   if(group.hasAttribute('data-poi-id')&&group.dataset.poiId!=='159309042')return true;
   if(group.contains(dates[0]))break;
   if(foreign.test(group.getAttribute('aria-label')||''))return true;
   for(const h of group.children){
    if(h.matches(schedule)&&visible(h))return true;
    if(!h.matches('h1,h2,h3,h4,[role=heading],[class*=title i]')||!visible(h))continue;
    if(foreign.test(txt(h))||(h.matches('[class*=activityTitle i],[class*=eventTitle i],[class*=showTitle i]')&&
       !/(?:COMICUP|CP)33(?!\d)|2026上海动漫文化博览会/i.test(txt(h))))return true;
   }
  }
  return false;
 }
 // A generic "buy" button, app handoff, news, and a range spanning both days
 // cannot establish stock. Read only a unique, visible, scoped ticket row.
 function stock(day){
  const candidates=q('li,tr,article,[role=option],[data-ticket-id],[class*=ticket-item],[class*=ticketItem],[class*=ticket_item],[class*=sku-item],[class*=skuItem],[class*=sku_item],[class*=price-item],[class*=priceItem],[class*=price_item],[class*=ticket-card]');
  const matching=candidates.filter(e=>{
   if(e.closest(unrelated))return false;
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
   return prices.length===1&&Number(prices[0][1]||prices[0][2])===108&&(!trip||!otherEvent(e));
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
 if(key==='feed'&&location.origin==='https://www.allcpp.cn'&&location.pathname==='/allcpp/event/event.do'&&
    new URL(location.href).searchParams.getAll('event').join(',')==='7454'&&/COMICUP\s*33(?!\d)/.test(body)){
  const list=q('.notice-li .n-title').filter(e=>e.origin===location.origin&&/^\/w\/\d+\.do$/.test(e.pathname))
    .map(e=>[e.pathname,txt(e).slice(0,100)]);
  if(list.length)return {...base,list};
  // Wait for the actual empty-state message, not the initial loading shell.
  if(http===200&&document.readyState==='complete'&&base.age>=3){
   const box=one('#notice-box.right-box'), title=one('#notice-box>h1.title');
   // CPP hides its zero badge with display:none on some layouts. Only the
   // badge may be hidden; the title and the empty-state paragraph must render.
   const counts=title?.querySelectorAll(':scope>.num'), count=counts?.length===1&&counts[0];
   const zero=count&&count.childElementCount===0&&count.textContent.trim()==='(0)'&&
     title.textContent.replace(/\s/g,'')==='活动公告(0)'&&
     ((visible(count)&&txt(title)==='活动公告(0)')||
      (getComputedStyle(count).display==='none'&&txt(title)==='活动公告'));
   const notices=one('#notice-box>ul#notice-list.right-box-cont'), empty=one('#notice-list>p.none');
   if(box&&!box.closest(unrelated)&&!box.closest('[aria-busy=true]')&&!box.querySelector('[aria-busy=true],.notice-li')&&
      zero&&notices?.childElementCount===1&&
      notices.firstElementChild===empty&&txt(empty)==='暂无公告'&&notices.textContent.trim()==='暂无公告')
    return {...base,list:[],empty:true};
  }
 }
 if(key==='cpp'&&location.origin==='https://cp.allcpp.cn'&&location.pathname==='/ticket/detail'&&
    new URL(location.href).searchParams.getAll('event').join(',')==='7454'&&/COMICUP\s*33(?!\d)/.test(body)&&/2026-12-2[67](?!\d)/.test(body)){
  const stocks=[26,27].map(stock).filter(Boolean);
  // Only the standalone admission line counts. Bundle descriptions also mention 108 元.
  const details=q('h3.event-desc-title').filter(e=>!e.closest(unrelated)&&txt(e)==='门票详情');
  const prices=details.length===1?lines(details[0].nextSibling,true)
    .filter(s=>/^[①-⑳]?单日普通票[=＝]/.test(s)):[];
  const fee=prices.length===1&&/^[①-⑳]?单日普通票[=＝]108元$/.test(prices[0])?{ticketPriceFen:10800}:{};
  if(body.includes('不支持网页购票')&&body.includes('CPP手机应用'))return {...base,label:'app',stocks,...fee};
  if(body.includes('门票详情')||stocks.length)return {...base,label:'changed',stocks,...fee};
 }
 if(trip){
  if(!scheduleVerified)return {...base,error:'read'};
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
