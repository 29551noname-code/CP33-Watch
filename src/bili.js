(async()=>{
  const inspectOnly=false;
  const stamp=Math.floor(performance.timeOrigin);
  const u=new URL(location.href);
  const project=u.origin==='https://show.bilibili.com'&&!u.username&&!u.password&&
    u.pathname==='/platform/detail.html'&&u.searchParams.getAll('id').join()==='1008877';
  const titled=/(?:^|[^a-z0-9])CP\s*33(?![a-z0-9])/i.test(document.title);
  const idle=document.hidden&&!document.hasFocus()&&!document.querySelector('textarea:focus,input:focus,[contenteditable=true]:focus');
  // The public desktop detail page gates comments separately from ticket details.
  const gateText=document.title+(document.body?.innerText||'').replace(/\s/g,'').replace(/请先登录后发表评论/g,'');
  const challenge=project&&(
    !!document.querySelector('iframe[src*="captcha" i],iframe[src*="geetest" i],iframe[src*="passport.bilibili.com"],[class*="captcha" i],[id*="captcha" i],[class*="geetest" i],[id*="geetest" i],.bili-mini-login,.login-dialog,.login-modal,.login-popup,.verify-dialog')||
    /安全验证|滑动验证|请(?:完成|重新|先|通过)验证|验证(?:失败|未通过)|请(?:先|重新)登录|请登录后|登录后(?:继续|查看)|登录(?:失效|已过期|验证)|扫码登录|访问(?:过于)?频繁/.test(gateText));
  if(inspectOnly){
    // A user-restored tab must show ticket details. This probe never requests data.
    let ready=false;
    if(project&&titled&&idle&&!challenge&&document.readyState==='complete'&&document.body&&
       Number.isSafeInteger(stamp)&&stamp>0){
      const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
      const parts=[];
      for(let node=walker.nextNode();node;node=walker.nextNode()){
        const e=node.parentElement,s=node.data.trim();
        if(!s||!e||e.closest('script,style,template,noscript,nav,footer,aside,[hidden],[aria-hidden=true],[class*="recommend" i]'))continue;
        if(!e.getClientRects().length||getComputedStyle(e).visibility!=='visible')continue;
        let transparent=false;
        for(let p=e;p;p=p.parentElement)if(+getComputedStyle(p).opacity===0){transparent=true;break;}
        if(!transparent)parts.push(s);
      }
      const text=parts.join(' ');
      const price=/(?:[¥￥]|票价|价格|售价)\s*[：:]?\s*108(?:\.0{1,2})?(?![\d.]|\s*\.)|(?:^|[^\d.])108(?:\.0{1,2})?\s*元/.test(text);
      const dates=text.matchAll(/(?:^|[^\d])(?:(20\d{2})\s*[年.\/-]\s*)?12\s*[月.\/-]\s*2[67](?!\d)/g);
      // Some desktop pages only offer an App handoff. This confirms page identity,
      // never stock. Require all four observed event details together.
      const compact=text.replace(/\s/g,'');
      const appOnly=compact.includes('上海·COMICUP33·2026动漫文化博览会（CP33）')&&
        compact.includes('时间：2026.12.26-12.27（以现场为准）')&&compact.includes('国家会展中心')&&
        compact.includes('为了更好的购票体验，请您前往哔哩哔哩App购买');
      ready=appOnly||(price&&[...dates].some(d=>!d[1]||d[1]==='2026'));
    }
    return {local:true,stamp,ready};
  }
  if(!project)return {error:'away',stamp};
  if(challenge)return {error:'challenge',stamp};
  if(!titled)return {error:'away',stamp};
  if(!idle)return {error:'busy',stamp};
  let retry=null;
  try{
    // Anonymous read of the same-origin public project description. No account or order APIs.
    const r=await fetch('/api/ticket/project/getV2?version=134&id=1008877',
       {credentials:'omit',cache:'default',mode:'same-origin',redirect:'error',signal:AbortSignal.timeout(8500)});
    retry=r.headers.get('Retry-After')??null;
    if(!r.ok)return {http:r.status,retry,stamp};
    const a=await r.json(),d=a?.data;
    if(a?.code!==0||a.success!==true||!d)return {error:'api',code:a?.code,retry,stamp};
    const cc=r.headers.get('Cache-Control')||'';
    const maxAge=Number(cc.match(/(?:^|,)\s*max-age=(\d+)/i)?.[1]||0);
    const freshFor=/no-cache|no-store/i.test(cc)?0:Math.max(0,maxAge-Number(r.headers.get('Age')||0));
    return {code:a.code,success:a.success,id:d.id,name:d.name,freshFor,stamp,
      labels:(d.screen_list||[]).map(s=>({id:s.id,name:s.name,start:s.start_time,
        rows:(s.ticket_list||[]).map(t=>({id:t.id,desc:t.desc,price:t.price,
          status:t.sale_flag?.display_name??(typeof t.sale_flag==='string'?t.sale_flag:''),
          start:t.sale_start,end:t.sale_end}))}))};
  }catch(e){return {error:'read',retry,stamp};}
})()
