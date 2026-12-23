"""Decision rules for the exact observed CP33 ticket. No browser dependencies."""
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from datetime import datetime, timedelta, timezone
import re
from dataclasses import replace
from paths import ASSETS as ROOT, STATE as BASE
from monitor import Signal, Target, XM, Watch, xiaomang, bili_label
TZ=timezone(timedelta(hours=8))
END=datetime(2026,12,26,tzinfo=TZ).timestamp()
TITLE='上海·COMICUP 33 · 2026动漫文化博览会（CP33）'
B=Target('bili','1008877','round-1','2026-12-26','2026-12-26','普通票',10800)
DAYS=(26,27)
B_TARGETS={26:B,27:replace(B,day='2026-12-27',session='2026-12-27')}
B_IDS={26:(1045642,1798250400,2001189),27:(1045643,1798336800,2001190)}
XM_TARGETS={26:XM,27:replace(XM,day='2026-12-27',session='day2')}
URL={'b':'https://show.bilibili.com/platform/detail.html?id=1008877',
     'xm':'https://m.ecom.mgtv.com/good-detail/279514',
     'feed':'https://www.allcpp.cn/allcpp/event/event.do?event=7454',
     'cpp':'https://cp.allcpp.cn/ticket/detail?event=7454',
     'qgm':'https://web.qigumi.com/share/goodsDetails?goods_id=300083295',
     'trip':'https://m.ctrip.com/webapp/trip-events/detail/v2/159309042',
     'guideRoute':'https://m.ecom.mgtv.com/grab-guide?goods_id=279514&act_id=1096',
     'orders':'https://m.ecom.mgtv.com/order-list'}
SHORT='https://d.tazai.com/zK-Qc'
NAMES={'returns':'回流动态','wechat':'携程微信入口','organizer':'主办方公告','b':'B 站会员购','xm':'小芒','cpp':'CPP 购票','feed':'CPP 公告','trip':'携程','qgm':'奇谷米'}
NOTICE=re.compile('开票|开售|放票|售票|票务|门票|预售|抢票|预约购票|购票通知|补票|二售|售罄|余票|回流|加售|加票|增售|退票')
KNOWN={'/w/6034081.do':'CP33门票预约Q&A','/w/6033879.do':'CP33第一波门票预约12月17日19:00开启'}

def allowed(k,raw):
    u,v=urlsplit(raw),urlsplit(URL[k])
    if (u.scheme,u.netloc,u.path)!=(v.scheme,v.netloc,v.path):return False
    got=parse_qs(u.query, keep_blank_values=True)
    return all(got.get(n)==vals for n,vals in parse_qs(v.query).items())

def b_status(d,day=26):
    target=B_TARGETS[day]
    screen_id,start_time,ticket_id=B_IDS[day]
    if not (isinstance(d,dict) and d.get('code')==0 and d.get('success') is True and
            d.get('id')==1008877 and d.get('name')==TITLE and isinstance(d.get('labels'),list)):
        return Signal.UNKNOWN,'项目未核实',''
    screens=d['labels']
    found=[s for s in screens if isinstance(s,dict) and
           (s.get('id')==screen_id or str(s.get('name')).strip()==target.day)]
    if not found:return Signal.UNKNOWN,f'本次未匹配到 {day} 日场次',''
    if len(found)>1:return Signal.UNKNOWN,f'{day} 日匹配到多个场次',''
    s=found[0]
    if (s.get('id')!=screen_id or str(s.get('name')).strip()!=target.day or
        s.get('start')!=start_time or not isinstance(s.get('rows'),list)):
        return Signal.UNKNOWN,'场次编号或时间变化',''
    rows=[t for t in s['rows'] if isinstance(t,dict) and
          (str(t.get('desc')).strip()==target.tier or t.get('id')==ticket_id)]
    if len(rows)!=1:return Signal.UNKNOWN,f'{day} 日票档缺失或重名',''
    t=rows[0]
    if (str(t.get('desc')).strip()!=target.tier or t.get('price')!=target.price_fen or t.get('id')!=ticket_id):
        return Signal.UNKNOWN,'票档或单价变更',''
    label=t.get('status')
    if not isinstance(label,str) or not re.fullmatch(r'[\w·， ()（）！-]{1,24}',label):
        return Signal.UNKNOWN,f'{day} 日票档无有效状态',''
    label=label.strip()
    payload={'code':0,'success':True,'data':{'name':TITLE,'screen_list':[
        {'name':target.day,'ticket_list':[{'desc':target.tier,'sale_flag':label}]}]}}
    sig=bili_label(payload,target,listing='1008877',wave=target.wave,project=TITLE)
    if label in ('已售完','已售空','已结束','不可售','已停售'):sig=Signal.CLOSED
    changed=''
    if t.get('start')!='2026-12-17 19:00:00' or t.get('end')!='2026-12-25 23:59:59':
        changed='票档开售或结束时间变更，请核实新一轮'
        if isinstance(t.get('start'),str) and re.fullmatch(r'[\d :/-]{10,19}',t['start']):
            changed+='，页面开售时间 '+t['start']
    return sig,f'{day} 日普通票 108 元 · '+label,changed

def positive_stock(k,d,closed=False):
    row=d.get('stock')
    return (k in ('cpp','trip','qgm') and isinstance(row,dict) and
            row.get('date') in ('2026-12-26','2026-12-27') and row.get('tier')=='普通票' and row.get('fen')==10800 and
            row.get('status') in (('售罄','已售罄','无票') if closed else ('有票','可购买','在售','有余票')))

def channel(k,d):
    if k=='feed':
        if d.get('empty') is True and d.get('list')==[]:
            return '活动页显示暂无公告 · 回流消息请看主办方动态','',URL[k]
        updates=[(p,t) for p,t in d['list'] if NOTICE.search(t) and KNOWN.get(p)!=t]
        if updates:
            p,t=updates[0]
            return t,'票务公告更新，请核对 '+t,'https://www.allcpp.cn'+p+'?redirect=false'
        return '未见新增票务公告','',URL[k]
    if k=='cpp' and d['label']=='app':
        price='单日普通票 108 元 · ' if d.get('ticketPriceFen')==10800 else ''
        return price+'仅限 CPP 手机应用购票 · 分日库存未知','',URL[k]
    if k=='trip' and d['label']=='立即前往APP购票':return '网页引导至携程 App · 分日库存未知','',URL[k]
    if (k=='qgm' and d['label']=='立即购买' and d.get('price') in ('¥108.00','￥108.00')
            and d.get('disabled') is False):
        return '仅展示 108 元入口 · 分日库存未知','',URL[k]
    label=d['label'] if k!='cpp' else '网页购票说明变化'
    if k=='qgm':label+=' '+str(d.get('price',''))+('（按钮不可用）' if d.get('disabled') else '')
    return label+' · 分日库存未知','活动页入口有变化，尚未确认两天的余票。'+label,URL[k]

def eligible(d):
    return (d.get('state')=='entry' and d.get('kind')=='buy' and d.get('hidden') is True and
            d.get('idle') is True and d.get('preset') is True and isinstance(d.get('stamp'),int))

def period(k,hour=None,down=False):
    """Use the same schedule all day. Xiaomang waits for each complete page."""
    if k=='orders':return 1800
    if k=='b':return 0.89
    if k=='xm':return 1
    if k=='feed':return 30
    if k=='returns':return 300
    if k in ('organizer','wechat','release'):return 1800
    return 60
