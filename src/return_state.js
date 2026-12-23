((days=[26]) => {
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
  const disabled = e=>!e||!!e.closest('[disabled],[aria-disabled="true"],.disabled,.is-disabled,.sold-out,.no_store,.soldout,.no-stock,.out-stock')||getComputedStyle(e).pointerEvents==='none';
  if (visible('iframe[src*="captcha"],[class*="captcha"],.van-dialog,[role=alertdialog]').length) return result('blocked');
  const panel = solo('.ticket-content-box');
  const footer = solo('.m-footer__content-right');
  if (!panel||!footer||!text(footer)||!text(solo('.ticket-time'))||!text(solo('.base-info .price-wrap',panel))) return result('loading');
  if (document.title!=='2026上海动漫文化博览会'||text(solo('.ticket-time'))!=='12.26~12.27'||text(solo('.address-box .left',panel))!=='国家会展中心（上海）') return result('mismatch');
  const price=e=>/^[¥￥]108(\.00)?$/.test(text(e));
  if (!price(solo('.base-info .price-wrap',panel))) return result('price');
  const box=solo('.van-popup--bottom.common-pop');
  if(box){
    const rows=visible('.sku-item',box);
    if(rows.length>2||!price(solo('.buy-price',box))||!text(box).includes('2026上海动漫文化博览会'))return result('panel');
    const options=[];
    let sold=0;
    for(const date of days){
      const label='12月'+date+'日day'+(date-25);
      const matches=rows.filter(el=>text(el).toLowerCase().startsWith(label));
      if(matches.length>1)return result('panel');
      if(!matches.length)continue;
      const el=matches[0];
      if(disabled(el)||/disable|sold|no.store|empty|no.stock|stock.out|out.stock|lack|unavailable/i.test(el.className)||
         /售罄|无票|售完|售空|缺货|无货|抢光|备货中|不可售/.test(text(el))){sold++;continue}
      if(text(el).toLowerCase()!==label)return result('panel');
      options.push({date,el});
    }
    if(!options.length)return result('panel',sold?'unavailable':'unknown');
    const active=options.find(o=>o.el===solo('.sku-item.active',box));
    const go=solo('.footer-btn',box);
    if(active&&solo('input',box)?.value==='1'&&go&&!disabled(go)&&/^(确定|确认|立即购买|下一步|立即购票|确认购票|确认购买|确认选票)$/.test(text(go)))
      return {...result('panel','selected'),date:active.date};
    return result('panel','possible');
  }
  if(visible('.van-overlay,.van-popup--bottom').length) return result('blocked');
  const f=text(footer);
  if (visible('.footer-info_goods_down').some(e=>/已下架/.test(text(e))) || /已下架/.test(f)) return result('no_store','unknown','delisted');
  if (visible('.ticket-sale .btn-subtitle',footer).some(e=>/开抢|开售/.test(text(e)))) return result('no_store','unknown','next_round');
  if (f==='备货中') return result('no_store','unknown','restocking');
  if (/售罄|已售完|已抢光|无票|暂时缺货|缺货|已售空|到货提醒/.test(f)) return result('no_store','unknown','sold_out');
  if (/排队|验证码|请验证|重试|系统繁忙/.test(f)) return result('blocked');
  if (/已结束|已下架|停止售票/.test(f)) return result('ended');
  const btn=solo('.base-btn.common-btn',footer);
  const buy=btn&&/^(立即购买|立即抢购|立即抢票|立即购票|选票)$/.test(text(btn));
  if (buy&&!disabled(btn)&&['DIV','BUTTON'].includes(btn.tagName)&&!btn.closest('form,a'))return result('entry','unknown','buy');
  if (buy&&disabled(btn))return result('no_store','unknown','disabled');
  if (/立即购票|立即抢购|立即购买|选购|选票|立即抢票|马上抢/.test(f)) return result('possible');
  return result('changed');
})()
