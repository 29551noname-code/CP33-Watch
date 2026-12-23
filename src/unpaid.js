// Return only a status code or a one-session, salted comparison value. No form values leave the page.
(async function cp33Unpaid(action, salt, reference, days=[26], bound=null, count=1) {
  const host=location.origin==='https://m.ecom.mgtv.com', path=location.pathname;
  if(!host) return 'foreign';
  if(!Array.isArray(days)||days[0]!==26||!(days.length===1||days.length===2&&days[1]===27)||
     (bound!==null&&!days.includes(bound))||![1,2].includes(count))return 'mismatch';
  const sum=108*count;
  const tag=(state,day)=>days.length===1?state:state+':'+day;
  function orderDay(s){
    if(/20(?!26)\d\d[.\/年-]12[.\/月-]2[67]|套组|套装|套票|双人票|双日|(?<!普)通票|VIP票|贵宾票|学生票|儿童票|优先票|非普通票|12(?:月|[.\/-])2[67]日?[~～至、—-]2[67]/i.test(s))return null;
    const matches=[];
    if(/12(?:月26日|[.\/-]26(?!\d))/.test(s))matches.push(26);
    if(/12(?:月27日|[.\/-]27(?!\d))/.test(s))matches.push(27);
    const day=matches[0];
    if(matches.length!==1||!days.includes(day)||(bound!==null&&day!==bound))return null;
    if([...s.matchAll(/day(\d+)/ig)].some(m=>Number(m[1])!==day-25))return null;
    return day;
  }
  const detail=path==='/good-detail/279514';
  const visible=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility==='visible'&&+getComputedStyle(e).opacity>0;
  const list=(s,r=document)=>[...r.querySelectorAll(s)].filter(visible);
  const single=(s,r=document)=>{let a=list(s,r);return a.length===1?a[0]:null};
  const strip=s=>(s||'').replace(/\s+/g,'');
  const txt=e=>strip(e?.innerText);
  const disabled=e=>!visible(e)||!!e.closest('[disabled],[aria-disabled=true],.disabled,.is-disabled,.no_store,.sold-out,.no-stock,.out-stock')||/disable|sold[-_]?out|out[-_]?stock|no[-_]?stock|no[-_]?store|unavailable/i.test(String(e.className))||getComputedStyle(e).pointerEvents==='none';
  const safe=e=>{
    if(disabled(e)||e.closest('a, [download], [formaction]'))return false;
    const r=e.getBoundingClientRect();
    return r.width>1 && r.height>1 && e.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
  };
  const signature=async (name,id)=>{
    if(!/^[\u3400-\u9fff·]{2,12}$/.test(name)||!/^\d{1,8}[*＊]{2,}[0-9Xx]{2,8}$/.test(id)||id.replace(/[*＊]/g,'').length<4)return '';
    const input=salt+'|'+name+'|'+id.toUpperCase().replace(/[*＊]+/,'*');
    const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(input));
    return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');
  };
  const title='2026上海动漫文化博览会';
  const exactFee=e=>/^[¥￥]108(?:\.00?)?$/.test(txt(e));
  const body=document.body?.innerText||'';
  const text=strip(body);
  if(['open','sku','submit','review'].includes(action)&&(!document.hidden||document.querySelector('textarea:focus,input:focus,[contenteditable=true]:focus')))return 'blocked';
  if(path==='/login'||document.title==='登录')return 'login';
  if(list('iframe[src*="captcha"],[class*="captcha"],.van-dialog,[role=alertdialog]').length||/操作频繁|访问频繁|请完成验证|正在排队|排队中|滑动验证/.test(text))return 'blocked';
  if(action==='empty'||action==='receipt'){
    if(path!=='/order-list')return 'wrong';
    if(txt(single('.order-list-header .tab-items > .tab-item.active'))!=='全部')return 'loading';
    const contents=list('.order-list-content');
    const items=contents.filter(e=>txt(e).includes(title)||txt(e).includes('CP33'));
    if(contents.length===1&&!items.length&&txt(single('.em-empty__text',contents[0]))==='没有相关订单'&&
       !list('.order-item,.order-list-item,.order-card,[data-order-id]',contents[0]).length)return 'empty';
    if(!items.length)return text.includes('没有更多')?'otherOrder':'loading';
    if(action!=='receipt'||items.length!==1)return 'existing';
    // Some builds wrap the whole list in .order-list-content. Never join a
    // status from one order with a date or price from a different order.
    const rows=list('.order-item,.order-list-item,.order-card,[data-order-id]',items[0]);
    const cards=rows.filter(e=>!rows.some(other=>other!==e&&other.contains(e)));
    const matching=cards.filter(e=>txt(e).includes(title)||txt(e).includes('CP33'));
    if(cards.length&&matching.length!==1)return 'existing';
    const item=(matching[0]||items[0]).innerText;
    const compact=strip(item);
    const date=orderDay(compact);
    if(!date)return 'existing';
    const fees=[...item.matchAll(/[¥￥]\s*(\d+(?:\.\d+)?)/g)].map(m=>Number(m[1]));
    const totals=[...item.matchAll(/(?:合计|总计|实付|应付|需支付|订单总额)(?:金额|款)?\s*[：:]?\s*[¥￥]?\s*(\d+(?:\.\d+)?)/g)];
    if(!(fees.includes(108)||fees.includes(sum))||fees.some(n=>n!==108&&n!==sum&&n!==0)||totals.some(m=>Number(m[1])!==sum))return 'existing';
    const amounts=[...item.matchAll(/(?:[×xX✕]|数量\s*[：:]?|共计?)\s*(\d+)\s*(?:张|件|份)?/g)];
    if(!amounts.length||amounts.some(m=>Number(m[1])!==count)||(count===1?/(?:[2-9]|\d{2,})\s*(?:张|件|份)票?/:/(?:[3-9]|\d{2,})\s*(?:张|件|份)票?/).test(item))return 'existing';
    const waiting=(compact.match(/待支付|待付款|等待(?:买家)?付[款钱]|等待支付/g)||[]).length;
    const paid=/已付款|已支付|交易成功|支付成功/.test(compact);
    const ended=/已取消|已关闭|交易关闭|支付超时|已过期|支付已失效/.test(compact);
    if(/退款中|已退款|待发货|待收货|已发货|待使用|待核销|已完成/.test(compact))return 'existing';
    if(!waiting&&paid!==ended)return tag(paid?'paid':'closed',date);
    return waiting===1&&!paid&&!ended?tag('pending',date):'existing';
  }
  if(action==='reference'){
    const query=new URLSearchParams(location.search);
    if(path!=='/grab-guide'||query.getAll('goods_id').join()!=='279514'||query.getAll('act_id').join()!=='1096')return 'wrong';
    const v=single('.presets-viewer');
    if(!v)return 'loading';
    // The page renders one .spec-info block with two lines for each saved person.
    const people=list('.spec-info',v).map(e=>list('.item-line',e).map(txt));
    if(txt(single('.presets-ok .text',v))!=='已预选'||people.length!==count||list('.spec-info .item-line',v).length!==2*count||
       people.some(lines=>lines.length!==2||!lines[0].startsWith('观演人')||!lines[1].startsWith('身份证')))return 'viewer';
    const values=[];
    for(const lines of people)values.push(await signature(lines[0].split(/[：:]/).pop(),lines[1].split(/[：:]/).pop()));
    return values.every(Boolean)&&new Set(values).size===count?values.sort().join(''):'viewer';
  }
  if(!/^(?:[a-f0-9]{64})+$/.test(reference||'')||reference.length!==64*count)return 'viewer';
  if(action==='open'){
    if(list('.footer-info_goods_down').length||/已下架|备货中|已售罄/.test(txt(single('.m-footer__content-right'))))return 'noEntry';
    if(!detail||document.title!==title||txt(single('.ticket-time'))!=='12.26~12.27'||txt(single('.ticket-content-box .address-box .left'))!=='国家会展中心（上海）'||!exactFee(single('.ticket-content-box .base-info .price-wrap')))return 'mismatch';
    if(txt(single('.ticket-content-box .guide-box .right .btn'))!=='已设置')return 'viewer';
    if(list('.van-overlay,.van-popup--bottom,.m-sku__picker').length)return 'blocked';
    const e=single('.m-footer__content-right .base-btn.common-btn');
    if(!e||!/^(立即购买|立即抢购|立即抢票|立即购票|选票)$/.test(txt(e))||!['DIV','BUTTON'].includes(e.tagName)||e.closest('form')||!safe(e))return 'noEntry';
    if(window.__cp33Opened)return 'repeat';
    window.__cp33Opened=true;e.click();return 'opened';
  }
  const checkout=!detail&&/(?:order|checkout|trade|settle|buy|ticket)/i.test(path)&&/确认订单|订单确认/.test(document.title+' '+body.slice(0,100));
  if(action==='sku'){
    if(checkout)return 'checkout';
    if(!detail)return 'loading';
    const box=single('.van-popup--bottom.common-pop');
    if(!box||!list('.sku-item',box).length)return 'loading';
    if(!txt(box).includes(title)||!exactFee(single('.buy-price',box)))return 'price';
    const rows=list('.sku-item',box),options=[];
    if(rows.length>2)return 'ambiguous';
    for(const date of days){
      const label='12月'+date+'日day'+(date-25);
      const group=rows.filter(e=>txt(e).toLowerCase().startsWith(label));
      if(group.length>1)return 'ambiguous';
      const el=group[0];
      if(!el||disabled(el)||/售罄|售完|售空|抢光|无票|缺货|无货|备货中|不可售/.test(txt(el)))continue;
      if(txt(el).toLowerCase()!==label)return 'ambiguous';
      if((window.__cp33Few||[]).includes(date))continue;
      options.push({el,date});
    }
    if(!options.length)return window.__cp33Few?'few':'noDay';
    const {el:day,date}=options.find(o=>o.date===window.__cp33Day)||options[0];
    if(bound!==null&&date!==bound)return 'mismatch';
    if(!day.classList.contains('active')){
      if(window.__cp33Day===date)return 'loading';
      if(!safe(day))return 'blocked';
      window.__cp33Day=date;day.click();return 'loading';
    }
    const qty=single('input',box);
    if(single('.sku-item.active',box)!==day||!qty||!['text','number','tel'].includes(qty.type))return 'qty';
    if(count===2&&qty.value==='1'){
      // One step up for this day, at most once. A greyed-out plus means the
      // stock or the account limit does not allow two.
      if(window.__cp33Plus===date)return 'loading';
      const plus=single('.m-steper__plus',box);
      if(!plus)return 'qty';
      if(disabled(plus)){window.__cp33Few=[...(window.__cp33Few||[]),date];return options.length>1?'loading':'few';}
      if(!safe(plus))return 'blocked';
      window.__cp33Plus=date;plus.click();return 'loading';
    }
    if(qty.value!==String(count))return 'qty';
    if(list('.sku-item',box).length>2||/预约|取消|需加购|确认支付|开通会员|自动扣款/.test(txt(box)))return 'ambiguous';
    const go=single('.footer-btn',box);
    if(!go||!/^(确定|确认|立即购买|立即购票|下一步|确认购票|确认购买|确认选票)$/.test(txt(go))||go.closest('form')||!safe(go))return 'handoff';
    if(window.__cp33Chosen)return 'repeat';
    window.__cp33Chosen=true;go.click();return tag('chosen',date);
  }
  if(action==='outcome'){
    if(/库存不足|已售罄|已抢光|已售完|提交失败|余票不足/.test(text))return 'rejected';
    if(/待支付|待付款|订单提交成功|下单成功|已生成订单|收银台|支付剩余时间|剩余支付时间/.test(document.title+text))return 'paymentPage';
    return 'loading';
  }
  if(action!=='review'&&action!=='submit')return 'wrong';
  if(!checkout||!text.includes('提交订单'))return 'loading';
  const date=orderDay(text);
  if(!text.includes(title)||!date||(days.length>1&&action==='submit'&&bound!==date))return 'mismatch';
  if(/免密|自动扣|免付|代扣|自动续|开通会员|下单即扣|支付并|立即支付|确认支付|免输入密码|去支付|确认付款|添加观演人后|收货地址|运费险|库存不足|选票已失效|已售完|售罄|缺货|无票/.test(text))return 'handoff';
  if(list('.van-overlay,.van-popup--bottom,[role=dialog]:not(.van-toast--loading)').length)return 'blocked';
  const quantities=[...body.matchAll(/(?:[×xX✕]|数量\s*[：:]?|共计?|合计数量\s*[：:]?)\s*(\d+)(?:\s*[张件份])?(?![0-9])/g)].map(m=>m[1]);
  if(!quantities.length||quantities.some(n=>n!==String(count))||(count===1?/[2-9]\s*(?:张|份|位观演人)/:/(?:[3-9]|\d{2,})\s*(?:张|份|位观演人)/).test(body))return 'qty';
  const money=[...body.matchAll(/[¥￥]\s*(\d+(?:\.\d+)?)/g)].map(m=>Number(m[1]));
  const total=[...body.matchAll(/(?:实付(?:款|金额|款金额)?|应付(?:金额)?|合计(?:金额)?|总计|须支付|需支付|订单金额|总金额)\s*[：:]?\s*[¥￥]\s*(\d+(?:\.\d+)?)/g)];
  if(!total.length||total.some(m=>Number(m[1])!==sum)||money.some(x=>x!==0&&x!==108&&x!==sum))return 'price';
  if(!text.includes('观演人')&&!text.includes('观众')&&!text.includes('入场人'))return 'viewer';
  const cards=[...body.matchAll(/\d{1,8}[*＊]{2,}[0-9xX]{2,8}/g)].filter(m=>m[0].length>=13||/身份证|证件/.test(body.slice(Math.max(0,m.index-18),m.index)));
  if(cards.length!==count)return 'viewer';
  const saved=reference.match(/.{64}/g),found=new Set();
  for(const card of cards){
  const before=body.slice(Math.max(0,card.index-85),card.index);
  const names=before.split(/[\s：:,，|/（）()·•]+|观演人|观众|入场人|身份证号?|姓名|证件号码?/g).filter(x=>/^[\u3400-\u9fff]{2,12}$/.test(x));
  for(const name of new Set(names)){
    const value=await signature(name,card[0]);
    if(saved.includes(value)){found.add(value);break;}
  }
  }
  if(found.size!==count)return 'viewer';
  // The site only shows this box while a required agreement exists, and then
  // ignores the submit button until the buyer ticks it. That consent is theirs.
  if(list('.p-order-confirm__footer-info.checkbox').length)return 'agreement';
  const buttons=list('button,[role=button],.van-button,.submit-btn,.footer-btn,.btn,.order-submit,.submit,div,span').filter(e=>txt(e)==='提交订单');
  const targets=buttons.filter(e=>!buttons.some(other=>other!==e&&e.contains(other)));
  if(targets.length!==1||!safe(targets[0])||targets[0].closest('[aria-disabled=true],a,.disabled,[disabled]'))return 'blocked';
  if(location.origin!=='https://m.ecom.mgtv.com'||location.pathname!==path||document.body.innerText!==body)return 'loading';
  if(!document.hidden||document.hasFocus()||document.querySelector('textarea:focus,input:focus,[contenteditable=true]:focus'))return 'blocked';
  if(window.__cp33Ordered)return 'repeat';
  if(action==='review')return tag('verified',date);
  window.__cp33Ordered=true;
  targets[0].click();
  return 'clicked';
})

