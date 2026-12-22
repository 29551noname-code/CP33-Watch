(async()=>{
  const u=new URL(location.href);
  if(u.origin!=='https://show.bilibili.com'||u.pathname!=='/platform/detail.html'||
     u.searchParams.getAll('id').join()!=='1008877'||!document.title.includes('CP33'))return {error:'away'};
  if(!document.hidden||document.hasFocus()||document.querySelector('textarea:focus,input:focus,[contenteditable=true]:focus'))return {error:'busy'};
  if(document.querySelector('iframe[src*="captcha"],[class*="captcha"]'))return {error:'challenge'};
  try{
    // Anonymous read of the same-origin public project description. No account or order APIs.
    const r=await fetch('/api/ticket/project/getV2?version=134&id=1008877',
       {credentials:'omit',cache:'default',mode:'same-origin',redirect:'error',signal:AbortSignal.timeout(8500)});
    if(!r.ok)return {http:r.status,retry:r.headers.get('Retry-After')};
    const a=await r.json(),d=a.data;
    if(a.code!==0||a.success!==true||!d)return {error:'api',code:a.code};
    const cc=r.headers.get('Cache-Control')||'';
    const maxAge=Number(cc.match(/(?:^|,)\s*max-age=(\d+)/i)?.[1]||0);
    const freshFor=/no-cache|no-store/i.test(cc)?0:Math.max(0,maxAge-Number(r.headers.get('Age')||0));
    return {code:a.code,success:a.success,id:d.id,name:d.name,freshFor,
      labels:(d.screen_list||[]).map(s=>({id:s.id,name:s.name,start:s.start_time,
        rows:(s.ticket_list||[]).map(t=>({id:t.id,desc:t.desc,price:t.price,
          status:t.sale_flag?.display_name??(typeof t.sale_flag==='string'?t.sale_flag:''),
          start:t.sale_start,end:t.sale_end}))}))};
  }catch(e){return {error:'read'};}
})()
