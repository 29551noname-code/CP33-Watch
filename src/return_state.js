((days=[26], acknowledgeStamp=null) => {
  const url = new URL(location.href);
  const age = Math.round(performance.now()/1000);
  const result = (state, day='unknown', kind='') => ({
    state, day, kind, hidden:document.hidden, age, stamp:Math.floor(performance.timeOrigin),
    idle:!document.querySelector('input:focus,textarea:focus,select:focus,[contenteditable=true]:focus,button:focus') &&
      ![...document.querySelectorAll('form input,.van-overlay,.van-popup--bottom,.m-sku__picker,[role=dialog]:not(.van-toast--loading)')].some(displayed)
  });
  if (url.origin!=='https://m.ecom.mgtv.com') return result('away');
  if (url.pathname==='/login'||document.title==='登录') return result('login');
  if (url.pathname!=='/good-detail/279514') return result('away');
  const text = e=>(e?.innerText||'').replace(/\s/g,'');
  const all = (s,r=document)=>[...r.querySelectorAll(s)];
  function displayed(e) {
    if (!e || !e.getClientRects().length) return false;
    const s=getComputedStyle(e);
    return s.display!=='none' && s.visibility==='visible' && +s.opacity>0;
  };
  const visible=(s,r=document)=>all(s,r).filter(displayed);
  const solo=(s,r=document)=>{const a=visible(s,r);return a.length===1?a[0]:null};
  const disabled = e=>!e||!!e.closest('[disabled],[aria-disabled="true"],.disabled,.is-disabled,.sold-out,.no_store,.soldout,.no-stock,.out-stock,.stock-out,.will-sale,.footer-btn.gray,.base-btn.ticket-sale')||getComputedStyle(e).pointerEvents==='none';
  // The official SKU badge may be generated entirely by CSS, even on an active row.
  const stockBadge=e=>['::before','::after'].some(part=>
    /缺货|无货|售罄|售完|售空|抢光|无票|不可售|备货中/.test(getComputedStyle(e,part).content)
  );
  // A Vant transition can stay at opacity zero indefinitely on a hidden tab.
  // Such a layer can still intercept input. Don't use opacity to rule it out.
  const rendered=e=>e.getClientRects().length>0&&getComputedStyle(e).visibility==='visible';
  const layers=s=>all(s).filter(rendered);
  const busyInput=()=>!document.hidden||document.hasFocus()||!!document.querySelector('input:focus,textarea:focus,select:focus,[contenteditable=true]:focus');
  const hit=e=>{
    const r=e.getBoundingClientRect();
    return r.width>1&&r.height>1&&e.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
  };
  if (layers('iframe[src*="captcha"],[class*="captcha"],.van-dialog,[role=alertdialog]').length) return result('blocked');
  const panel = solo('.ticket-content-box');
  const footer = solo('.m-footer__content-right');
  if (!panel||!footer||!text(footer)||!text(solo('.ticket-time'))||!text(solo('.base-info .price-wrap',panel))) return result('loading');
  if (document.title!=='2026上海动漫文化博览会'||text(solo('.ticket-time'))!=='12.26~12.27'||text(solo('.address-box .left',panel))!=='国家会展中心（上海）') return result('mismatch');
  const price=e=>/^[¥￥]108(\.00)?$/.test(text(e));
  if (!price(solo('.base-info .price-wrap',panel))) return result('price');
  const rejected=window.__cp33StockRejected===true&&window.__cp33Opened===true;
  if(rejected&&(busyInput()||navigator.userActivation.hasBeenActive))return result('blocked');
  const modals=layers('.em-modal, .van-popup--center:not(.van-toast--loading), [role=dialog]:not(.van-toast--loading):not(.common-pop)')
    .filter(e=>!(rejected&&e.matches('.van-toast.van-toast--text')&&/^(商品)?库存不足$/.test(text(e))&&
       !e.querySelector('a,button,input,form,iframe,[role=button]')));
  if(modals.length){
    const dialog=modals[0];
    // Older runs could leave the manual picker covered by this fading toast.
    // Distinguish it from a captcha. This never authorizes a click or a reload.
    if(!rejected&&modals.length===1&&dialog.matches('.van-toast.van-toast--text')&&
       text(dialog)==='商品库存不足'&&dialog.textContent.trim()==='商品库存不足'&&
       !dialog.querySelector('a,button,input,form,iframe,[role=button]')&&
       solo('.van-popup--bottom.common-pop')&&!busyInput()&&
       !/排队中|操作频繁|访问频繁|请完成验证|滑动验证/.test(document.body.innerText))
      return result('panel','unavailable','stockNotice');
    const wrap=dialog.querySelector('.notice-modal-wrap');
    const ok=wrap?.querySelector('.sure-btn.confirm-btn');
    const normalized=(e)=>e?.textContent.replace(/\s/g,'');
    // A single, fixed informational acknowledgement only. Any other text,
    // legal choice, account check, captcha or link requires manual review.
    if(modals.length!==1||!dialog.matches('.em-modal')||!wrap||!ok||
       normalized(dialog)!=='实名制观演1.本活动需要实名制购票及入场。2.观演请本人携带购票时填写证件验证入场。3.购票完成后观演人信息不可更改，门票不可转让。知道了'||
       normalized(ok)!=='知道了'||normalized(wrap.querySelector('.title'))!=='实名制观演'||
       dialog.querySelectorAll('.confirm-btn').length!==1||!ok.matches('div')||
       dialog.querySelector('input,a,form,iframe,textarea,select,[role=checkbox],button,[contenteditable]')||
       layers('.van-popup--bottom,.m-sku__picker').length||layers('.van-overlay').length!==1)return result('blocked');
    if(acknowledgeStamp===null)return result('notice');
    if(acknowledgeStamp!==Math.floor(performance.timeOrigin)||busyInput()||window.__cp33NoticeSeen||
       window.__cp33Opened||disabled(ok)||!hit(ok)||text(solo('.guide-box .right .btn',panel))!=='已设置'||
       [401,403,412,429].includes(performance.getEntriesByType('navigation')[0]?.responseStatus)||
       /操作频繁|请求过于频繁|访问频繁|请完成验证|排队中|滑动验证/.test(document.body.innerText))return result('blocked');
    window.__cp33NoticeSeen=true;
    ok.click();
    return result('acknowledged');
  }
  if(acknowledgeStamp!==null)return result('changed');
  const box=solo('.van-popup--bottom.common-pop');
  if(box){
    const rows=visible('.sku-item',box);
    if(rows.length>2||!price(solo('.buy-price',box))||!text(box).includes('2026上海动漫文化博览会'))return result('panel');
    if(rejected)return result('panel','unavailable','stockRejected');
    const options=[];
    let sold=0;
    for(const date of days){
      const label='12月'+date+'日day'+(date-25);
      const matches=rows.filter(el=>text(el).toLowerCase().startsWith(label));
      if(matches.length>1)return result('panel');
      if(!matches.length)continue;
      const el=matches[0];
      if(disabled(el)||stockBadge(el)||!!el.querySelector('.sold-out,.out-stock')||/disable|sold|no.store|empty|no.stock|stock.out|lack|unavailable/i.test(el.className)||
         /售罄|无票|售完|售空|缺货|无货|抢光|备货中|不可售/.test(text(el))){sold++;continue}
      if(text(el).toLowerCase()!==label)return result('panel');
      options.push({date,el});
    }
    if(!options.length)return result('panel',sold?'unavailable':'unknown');
    const active=options.find(o=>o.el===solo('.sku-item.active',box));
    const go=solo('.footer-btn',box);
    if(active&&hit(active.el)&&solo('input',box)?.value==='1'&&go&&!disabled(go)&&hit(go)&&/^(确定|确认|立即购买|下一步|立即购票|确认购票|确认购买|确认选票)$/.test(text(go)))
      return {...result('panel','selected'),date:active.date};
    return result('panel','possible');
  }
  if(layers('.van-overlay,.van-popup--bottom,.m-sku__picker').length)return result('blocked');
  const f=text(footer);
  if (visible('.footer-info_goods_down').some(e=>/已下架/.test(text(e))) || /已下架/.test(f)) return result('no_store','unknown','delisted');
  if (visible('.ticket-sale .btn-subtitle',footer).some(e=>/开抢|开售/.test(text(e)))) return result('no_store','unknown','next_round');
  if (f==='备货中') return result('no_store','unknown','restocking');
  if (/售罄|已售完|已抢光|无票|暂时缺货|缺货|已售空|到货提醒/.test(f)) return result('no_store','unknown','sold_out');
  if (/排队|验证码|请验证|重试|系统繁忙/.test(f)) return result('blocked');
  if (/已结束|已下架|停止售票/.test(f)) return result('ended');
  if (solo('.ticket-sale .btn-subtitle',footer)&&/已预约|预约成功|倒计时|距开始|距开抢|距开售/.test(f)) return result('no_store','unknown','next_round');
  if (visible('.base-btn.will-sale,.base-btn.ticket-sale,.base-btn.no_store,.base-btn.disabled',footer).length)
    return result('no_store','unknown','disabled');
  const btn=solo('.base-btn.common-btn',footer);
  const buy=btn&&/^(立即购买|立即抢购|立即抢票|立即购票|选票)$/.test(text(btn));
  if (buy&&!disabled(btn)&&['DIV','BUTTON'].includes(btn.tagName)&&!btn.closest('form,a'))
    return hit(btn)?result('entry','unknown','buy'):result('obstructed');
  if (buy&&disabled(btn))return result('no_store','unknown','disabled');
  if (/立即购票|立即抢购|立即购买|选购|选票|立即抢票|马上抢/.test(f)) return result('possible');
  return result('changed');
})()
