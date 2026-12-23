"""Offline Bilibili probe checks. Only synthetic markup and a local fetch stub."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from background import Browser,TrialDirectory

TEST=r"""(async()=>{
if(location.href!=='about:blank'||!document.hidden)throw Error('Hidden test tab required');
const url='https://show.bilibili.com/platform/detail.html?id=1008877';
const title='上海·COMICUP 33 · 2026动漫文化博览会（CP33）';
const good='<main>2026年12月26日 <span>普通票 ￥</span><b>108.00</b></main>';
const comments='<p>请先登录后发表评论 (・ω・)</p>';
const desktop='<h1>'+title+'</h1><p>时间：2026.12.26-12.27（以现场为准）</p><p>国家会展中心</p>'+
  '<p>为了更好的购票体验，请您前往哔哩哔哩App购买</p>'+comments;
const local=(location,document,fetch)=>__LOCAL__;
const normal=(location,document,fetch)=>__NORMAL__;
let n=0,sent=0,clicked=0,failed=[];
document.addEventListener('click',()=>clicked++,true);
const check=(name,ok)=>{n++;if(!ok)failed.push(name)};
const stamp=Math.floor(performance.timeOrigin);
const fake=(args={})=>new Proxy(document,{get(d,k){
  if(Object.hasOwn(args,k))return args[k];
  const v=Reflect.get(d,k,d);
  return typeof v==='function'?v.bind(d):v;
}});
const deny=()=>{sent++;throw Error('Unexpected request')};
for(const [name,html,ready,href=url,label=title,opts={}] of [
  ['26',good,true],
  ['27','时间 2026.12.27 09:00 票价 108 元',true],
  ['without year','12月26日 ¥108',true],
  ['wrong host',good,false,url.replace('show.','www.')],
  ['wrong path',good,false,url.replace('detail','other')],
  ['wrong id',good,false,url.replace('1008877','1008878')],
  ['duplicate id',good,false,url+'&id=1008877'],
  ['wrong name',good,false,url,'CP330'],
  ['not complete',good,false,url,title,{readyState:'interactive'}],
  ['not hidden',good,false,url,title,{hidden:false}],
  ['focused',good,false,url,title,{hasFocus:()=>true}],
  ['no date','票价 108 元',false],
  ['wrong day',good.replace('26日','28日'),false],
  ['wrong year',good.replace('2026','2025'),false],
  ['wrong price',good.replace('108.00','108.50'),false],
  ['wrong amount',good.replace('108.00','1080'),false],
  ['unpriced','12月27日 余票108张',false],
  ['hidden','<div hidden>'+good+'</div>',false],
  ['transparent','<section style="opacity:0">'+good+'</section>',false],
  ['invisible','<section style="visibility:hidden">'+good+'</section>',false],
  ['recommendation','<div class="recommend">'+good+'</div>',false],
  ['captcha',good+'<div class="captcha"><button>验证</button></div>',false],
  ['verification',good+'<p>请完成安全验证</p>',false],
  ['login',good+'<div class="login-dialog">登录</div>',false],
  ['login text',good+'<p>请先登录</p>',false],
  ['desktop',desktop,true],
  ['priced comments',good+comments,true],
  ['no venue',desktop.replace('国家会展中心',''),false],
  ['no event',desktop.replace(title,''),false],
  ['wrong event',desktop.replace('CP33','CP330'),false],
  ['wrong desktop date',desktop.replace('2026.12.26','2026.12.28'),false],
  ['no app instruction',desktop.replace('哔哩哔哩App购买','其他平台购买'),false],
  ['failed verification',desktop+'<p>验证失败</p>',false],
  ['desktop sign in',desktop+'<p>请先登录后继续</p>',false],
  ['desktop captcha',desktop+'<div class="geetest_panel">请拖动滑块</div>',false],
]){
  document.title=label;
  document.body.innerHTML=html;
  const before=document.body.innerHTML;
  const out=await local({href},fake(opts),deny);
  check(name,out.local===true&&out.stamp===stamp&&out.ready===ready&&Object.keys(out).length===3&&
    !sent&&!clicked&&location.href==='about:blank'&&document.body.innerHTML===before);
  if(['captcha','verification','login','login text','wrong id','wrong name','not hidden',
      'failed verification','desktop sign in','desktop captcha'].includes(name)){
    const r=await normal({href},fake(opts),deny);
    check('stop '+name,r.stamp===stamp&&!!r.error&&!sent&&!clicked);
  }
}
document.title=title;
document.body.innerHTML=desktop;
const valid={code:0,success:true,data:{id:1008877,name:title,screen_list:[
  {id:1045642,ticket_list:[{price:10800,desc:'普通票',sale_flag:{display_name:'已售罄'}}]}]}};
for(const [name,status,payload,retry,ok] of [
  ['HTTP',429,'','120',r=>r.http===429],
  ['API',200,{code:-412},'Sun, 06 Nov 1994 08:49:37 GMT',r=>r.error==='api'&&r.code===-412],
  ['API empty',200,{code:-1},null,r=>r.error==='api'],
  ['invalid JSON',200,'{','15',r=>r.error==='read'],
  ['network',0,null,null,r=>r.error==='read'],
  ['normal',200,valid,null,r=>r.success===true&&r.id===1008877&&r.freshFor===6&&r.labels[0].rows[0].status==='已售罄']
]){
  let count=0,anonymous=false;
  const read=async(path,options)=>{
    count++;
    anonymous=path==='/api/ticket/project/getV2?version=134&id=1008877'&&options.credentials==='omit'&&
      options.mode==='same-origin'&&options.redirect==='error'&&(options.method||'GET')==='GET';
    if(!status)throw Error('simulated outage');
    const headers={'Cache-Control':'max-age=10',Age:'4'};
    if(retry!==null)headers['Retry-After']=retry;
    return new Response(typeof payload==='string'?payload:JSON.stringify(payload),{status,headers});
  };
  const r=await normal({href:url},fake(),read);
  check(name,anonymous&&count===1&&r.stamp===stamp&&ok(r)&&(r.success||r.retry===retry));
}
return {n,failed,sent,clicked};
})()"""

def run(kind='auto'):
    js=(ROOT/'src'/'bili.js').read_text(encoding='utf8').strip()
    assert js.count('const inspectOnly=false;')==1
    probe=js.replace('const inspectOnly=false;','const inspectOnly=true;')
    with TrialDirectory(prefix='CP33-dom-bili-') as trial:
        browser=Browser('http://127.0.0.1:1/',kind,trial=trial)
        try:
            tab=browser._create('about:blank',True)
            assert tab and browser.info(tab)['url']=='about:blank'
            out=browser.evaluate(tab,TEST.replace('__NORMAL__',js).replace('__LOCAL__',probe),timeout=8)
            print(json.dumps(out,ensure_ascii=False))
            assert out==dict(n=51,failed=[],sent=0,clicked=0)
            assert browser.info(tab)['url']=='about:blank'
        finally:
            browser.dispose()

if __name__=='__main__':
    run(sys.argv[1] if len(sys.argv)>1 else 'auto')
