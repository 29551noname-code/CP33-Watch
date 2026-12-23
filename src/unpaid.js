// Return only a status code or a one-session, salted comparison value. No form values leave the page.
(async function cp33Unpaid(action, salt, reference, days=[26], bound=null) {
  const host=location.origin==='https://m.ecom.mgtv.com', path=location.pathname;
  if(!host) return 'foreign';
  if(!Array.isArray(days)||days[0]!==26||!(days.length===1||days.length===2&&days[1]===27)||
     (bound!==null&&!days.includes(bound)))return 'mismatch';
  const tag=(state,day)=>days.length===1?state:state+':'+day;
  function orderDay(s){
    if(!s.includes('普通票'))return null;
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
  const disabled=e=>!visible(e)||!!e.closest('[disabled],[aria-disabled=true],.disabled,.is-disabled,.no_store,.sold-out,.soldout,.no-stock,.out-stock,.stock-out,.will-sale,.footer-btn.gray,.base-btn.ticket-sale')||/disable|sold[-_]?out|no[-_]?stock|no[-_]?store|unavailable/i.test(String(e.className))||getComputedStyle(e).pointerEvents==='none';
  // The official SKU badge may be generated entirely by CSS, even on an active row.
  const stockBadge=e=>['::before','::after'].some(part=>
    /缺货|无货|售罄|售完|售空|抢光|无票|不可售|备货中/.test(getComputedStyle(e,part).content)
  );
  const safe=e=>{
    if(disabled(e)||e.closest('a, [download], [formaction]'))return false;
    const r=e.getBoundingClientRect();
    return r.width>1 && r.height>1 && e.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
  };
  const controls='button,[role=button],.van-button,.submit-btn,.footer-btn,.btn,.order-submit,.submit';
  // Reject nested controls and composite actions, including labels invisible to innerText.
  function safeAction(e){
    if(!safe(e)||strip(e.textContent)!==txt(e)||e.closest('form,[form]')||
       e.parentElement?.closest(controls)||e.querySelector(controls+',a,input,select,textarea'))return false;
    const payment=/支付|付款|扣款|代扣|免密|免付|自动续|开通|收银|pay/i;
    const unsafe=node=>payment.test(strip(['aria-label','title','alt'].map(a=>node.getAttribute(a)||'').join(' ')))||
      ['::before','::after'].some(p=>payment.test(getComputedStyle(node,p).content));
    for(let n=e;n;n=n.parentElement){
      if(unsafe(n)||+getComputedStyle(n).opacity===0)return false;
    }
    return !e.hasAttribute('aria-labelledby')&&![...e.querySelectorAll('*')].some(unsafe);
  }
  const viewerName=s=>s.length>=2&&s.length<=12&&/^[\u3400-\u9fff]+(?:·[\u3400-\u9fff]+)*$/.test(s);
  const signature=async (name,id)=>{
    if(!viewerName(name)||!/^\d{1,8}[*＊]{2,}\d{1,7}[\dXx]$/.test(id)||id.replace(/[*＊]/g,'').length<4)return '';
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
    const matching=cards.filter(e=>txt(e).includes(title)||/CP33(?!\d)/.test(e.innerText));
    if(matching.length!==1)return 'existing';
    const item=matching[0].innerText;
    const compact=strip(item);
    const date=orderDay(compact);
    if(!date)return 'existing';
    const fees=[...item.matchAll(/[¥￥]\s*(\d+(?:\.\d+)?)/g)].map(m=>Number(m[1]));
    const totals=[...item.matchAll(/(?:合计|总计|实付|应付|需支付|订单总额)(?:金额|款)?\s*[：:]?\s*[¥￥]?\s*(\d+(?:\.\d+)?)/g)];
    if(!fees.includes(108)||fees.some(n=>n!==108&&n!==0)||totals.some(m=>Number(m[1])!==108))return 'existing';
    const amounts=[...item.matchAll(/(?:[×xX✕]|数量\s*[：:]?|共计?)\s*(\d+)\s*(?:张|件|份)?/g)];
    if(!amounts.length||amounts.some(m=>Number(m[1])!==1)||/(?:[2-9]|\d{2,})\s*(?:张|件|份)票?/.test(item))return 'existing';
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
    const cards=list('.presets-viewer');
    if(cards.length>1)return 'viewerMultiple';
    if(!cards.length)return 'loading';
    const v=cards[0],badges=list('.presets-ok .text',v);
    if(badges.length>1)return 'viewerFormat';
    const mark=txt(badges[0]);
    if(/^(?:未预选|暂未预选|尚未预选|未设置|暂无预选观演人)$/.test(mark||txt(v)))return 'viewerUnset';
    if(!mark)return 'loading';
    if(mark!=='已预选')return 'viewerFormat';
    // On a restored session the card, badge and two values can render separately.
    // Preserve label separators. Never combine fields from different viewer blocks.
    const rows=list('.spec-info .item-line',v);
    const lines=rows.map(e=>e.innerText.trim());
    if(lines.length<2||lines.some(s=>!s||/^(?:观演人(?:姓名)?|身份证(?:号(?:码)?)?)\s*[：:]?$/.test(s)))return 'loading';
    const names=lines.map(s=>s.match(/^观演人(?:姓名)?(?:\s*[：:]\s*|\s+)(.+)$/)).filter(Boolean);
    const ids=lines.map(s=>s.match(/^身份证(?:号(?:码)?)?(?:\s*[：:]\s*|\s+)(.+)$/)).filter(Boolean);
    if(names.length>1||ids.length>1)return 'viewerMultiple';
    if(lines.length!==2||names.length!==1||ids.length!==1||
       rows[0].closest('.spec-info')!==rows[1].closest('.spec-info'))return 'viewerFormat';
    const addr=location.href,prior=v.innerText;
    const value=await signature(names[0][1],ids[0][1]);
    if(!value)return 'viewerFormat';
    if(location.href!==addr||single('.presets-viewer')!==v||v.innerText!==prior)return 'loading';
    return value;
  }
  if(!/^[a-f0-9]{64}$/.test(reference||''))return 'viewer';
  if(action==='open'){
    if(document.hasFocus()||[...document.querySelectorAll('.em-modal,.van-overlay,.van-popup--bottom,.m-sku__picker,[role=dialog]:not(.van-toast--loading)')].some(e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible'))return 'obstructed';
    if(list('.footer-info_goods_down').length||/已下架|备货中|已售罄/.test(txt(single('.m-footer__content-right'))))return 'noEntry';
    if(!detail||document.title!==title||txt(single('.ticket-time'))!=='12.26~12.27'||txt(single('.ticket-content-box .address-box .left'))!=='国家会展中心（上海）'||!exactFee(single('.ticket-content-box .base-info .price-wrap')))return 'mismatch';
    if(txt(single('.ticket-content-box .guide-box .right .btn'))!=='已设置')return 'viewer';
    if(list('.van-overlay,.van-popup--bottom,.m-sku__picker').length)return 'blocked';
    const e=single('.m-footer__content-right .base-btn.common-btn');
    if(!e||!/^(立即购买|立即抢购|立即抢票|立即购票|选票)$/.test(txt(e))||!['DIV','BUTTON'].includes(e.tagName)||e.closest('form'))return 'noEntry';
    if(!safeAction(e))return 'obstructed';
    if(window.__cp33Opened)return 'repeat';
    window.__cp33Opened=true;e.click();return 'opened';
  }
  const checkout=!detail&&/(?:order|checkout|trade|settle|buy|ticket)/i.test(path)&&/确认订单|订单确认/.test(document.title+' '+body.slice(0,100));
  if(detail&&(action==='sku'||action==='review')){
    const toast=single('.van-toast,[role=status]');
    if(toast&&/库存不足|已抢光|已售罄|无票/.test(txt(toast))){
      // A hidden Vant toast can stay in its fade-out state indefinitely.
      // Only a plain stock rejection on our own picker may resume observation.
      const picker=single('.van-popup--bottom.common-pop');
      if(window.__cp33Opened===true&&!navigator.userActivation.hasBeenActive&&!document.hasFocus()&&
         toast.matches('.van-toast.van-toast--text')&&/^(商品)?库存不足$/.test(txt(toast))&&
         strip(toast.textContent)===txt(toast)&&!toast.querySelector(controls+',input,a,form,iframe')&&
         picker&&txt(picker).includes(title)&&exactFee(single('.buy-price',picker))&&
         !list('.em-modal,.van-popup--center,[role=dialog]').some(e=>e!==toast&&e!==picker)){
        window.__cp33StockRejected=true;
        return 'stockRejected';
      }
      return 'soldOut';
    }
  }
  if(action==='sku'){
    if(checkout)return 'checkout';
    if(!detail)return 'loading';
    const box=single('.van-popup--bottom.common-pop');
    if(!box||!list('.sku-item',box).length)return 'loading';
    if(list('.van-toast,[role=status]').some(e=>/库存不足|已抢光|已售罄|无票/.test(txt(e))))return 'soldOut';
    if(!txt(box).includes(title)||!exactFee(single('.buy-price',box)))return 'price';
    // This fixed warning describes the platform's quantity limit. Never exempt a control.
    const policy='友情提示：若商品订购数量和频次超出合理范围，经小芒平台系统判定，订单将会被取消。';
    const warning=single('.warn-tips > p.warn > span.txt',box);
    let actions=txt(box);
    if(warning&&warning.childElementCount===0&&txt(warning)===policy&&strip(warning.textContent)===policy&&
       !warning.closest(controls+',a,label,form,[role=button],[role=link],[onclick],[contenteditable]')){
      // The picker is a focusable dialog. Its tabindex does not make the text a button.
      let inert=!box.hasAttribute('role')||box.getAttribute('role')==='dialog';
      for(let n=warning;n&&n!==box;n=n.parentElement){
        if(n.matches('[role],[tabindex]')||n.onclick||getComputedStyle(n).cursor==='pointer'){inert=false;break;}
      }
      if(inert)actions=actions.replace(policy,'');
    }
    if(/预约|取消|需加购|确认支付|开通会员|自动扣款/.test(actions))return 'ambiguous';
    const rows=list('.sku-item',box),options=[];
    if(rows.length>2)return 'ambiguous';
    for(const date of days){
      const label='12月'+date+'日day'+(date-25);
      const group=rows.filter(e=>txt(e).toLowerCase().startsWith(label));
      if(group.length>1)return 'ambiguous';
      const el=group[0];
      if(!el||disabled(el)||stockBadge(el)||el.querySelector('.sold-out,.out-stock')||
         /disable|sold|no.store|empty|no.stock|stock.out|lack|unavailable/i.test(el.className)||
         /售罄|售完|售空|抢光|无票|缺货|无货|备货中|不可售/.test(txt(el)))continue;
      if(txt(el).toLowerCase()!==label)return 'ambiguous';
      options.push({el,date});
    }
    if(!options.length)return 'noDay';
    const {el:day,date}=options.find(o=>o.date===window.__cp33Day)||options[0];
    if(bound!==null&&date!==bound)return 'mismatch';
    // A sliding picker can have a layout box before it can be hit. Read only until settled.
    if(box.getAnimations().some(a=>a.playState==='running'&&['transform','translate','opacity'].includes(a.transitionProperty)))return 'loading';
    if(!safe(day))return 'blocked';
    if(!day.classList.contains('active')){
      if(window.__cp33Day===date)return 'loading';
      window.__cp33Day=date;day.click();return 'loading';
    }
    const qty=single('input',box);
    if(single('.sku-item.active',box)!==day||!qty||qty.value!=='1'||!['text','number','tel'].includes(qty.type))return 'qty';
    const go=single('.footer-btn',box);
    if(!go||!/^(确定|确认|立即购买|立即购票|下一步|确认购票|确认购买|确认选票)$/.test(txt(go))||!safeAction(go))return 'handoff';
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
  if(!quantities.length||quantities.some(n=>n!=='1')||/[2-9]\s*(?:张|份|位观演人)/.test(body))return 'qty';
  const money=[...body.matchAll(/[¥￥]\s*(\d+(?:\.\d+)?)/g)].map(m=>Number(m[1]));
  const total=[...body.matchAll(/(?:实付款?|应付(?:金额)?|合计(?:金额)?|总计|须支付|需支付|订单金额|总金额)\s*[：:]?\s*[¥￥]\s*(\d+(?:\.\d+)?)/g)];
  if(!total.length||total.some(m=>Number(m[1])!==108)||money.some(x=>x!==0&&x!==108))return 'price';
  if(!text.includes('观演人')&&!text.includes('观众')&&!text.includes('入场人'))return 'viewer';
  const cards=[...body.matchAll(/\d{1,8}[*＊]{2,}[0-9xX]{2,8}/g)].filter(m=>m[0].length>=13||/身份证|证件/.test(body.slice(Math.max(0,m.index-18),m.index)));
  if(cards.length!==1)return 'viewer';
  const before=body.slice(Math.max(0,cards[0].index-85),cards[0].index);
  const names=before.split(/[\s：:,，|/（）()•]+|观演人|观众|入场人|身份证号?|姓名|证件号码?/g).filter(viewerName);
  let same=false;
  for(const name of new Set(names)){
    if((await signature(name,cards[0][0]))===reference){same=true;break;}
  }
  if(!same)return 'viewer';
  const targets=list(controls).filter(e=>txt(e)==='提交订单');
  if(targets.length!==1||!safeAction(targets[0])||/并支付|并付款|同时付款|自动付款/.test(text))return 'blocked';
  if(location.origin!=='https://m.ecom.mgtv.com'||location.pathname!==path||document.body.innerText!==body)return 'loading';
  if(!document.hidden||document.hasFocus()||document.querySelector('textarea:focus,input:focus,[contenteditable=true]:focus'))return 'blocked';
  if(window.__cp33Ordered)return 'repeat';
  if(action==='review')return tag('verified',date);
  window.__cp33Ordered=true;
  targets[0].click();
  return 'clicked';
})

