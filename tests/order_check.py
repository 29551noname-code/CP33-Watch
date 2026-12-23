"""Offline order pages that must stop before the submit button. Local headless browser only."""
import sys,time
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
import rehearsal as r
import watch as w

SECOND="people.map(p=>'<div class=\"item\">"
CASES=[ # name, tickets, replacements in the simulated shop, expected words
 ('stranger',2,[(SECOND,"people.map((p,i)=>i?['测试丙',p[1]]:p).map(p=>'<div class=\"item\">")],'两位预选观演人'),
 ('same person twice',2,[(SECOND,"people.map(()=>people[0]).map(p=>'<div class=\"item\">")],'两位预选观演人'),
 ('one person missing',2,[(SECOND,"people.slice(0,1).map(p=>'<div class=\"item\">")],'两位预选观演人'),
 ('wrong total',2,[("<span>'+108*count+'</span>","<span>108</span>")],'216 元'),
 ('extra fee',1,[("<span>'+108*count+'</span>","<span>118</span>")],'108 元'),
 ('three tickets',2,[("普通票 x'+count+'张","普通票 x3张")],'数量为 2 张'),
 ('two when one was approved',1,[("普通票 x'+count+'张","普通票 x2张")],'数量为 1 张'),
 ('agreement',2,[("<footer>",'<footer><div class="p-order-confirm__footer-info left checkbox">我已知晓并同意《购票协议》</div>')],'勾选购票协议'),
 ('only one left on both days',2,[("day===26?1:4","day===26?1:1")],'不够 2 张'),
]
def check(kind,case):
    name,count,changes,words=case
    page=r.SCRIPT
    for old,new in changes:
        assert page.count(old)==1,(name,old)
        page=page.replace(old,new)
    class Pages(r.Pages):
        script=page
    with ThreadingHTTPServer(('127.0.0.1',0),Pages) as srv,TemporaryDirectory() as d:
        srv.submitted,srv.day,srv.count,srv.reads=False,27 if 'both days' in name else 26,count,0
        Thread(target=srv.serve_forever,daemon=True).start()
        c=r.LocalOnly(srv,d,kind)
        try:
            tabs={k:c.new_tab(w.URL[k]) for k in ('orders','guideRoute','xm')}
            job=w.order.Order(c,lambda *a:None,lambda:None,orders_tab=tabs['orders'],viewer_tab=tabs['guideRoute'],days=(26,27),count=count)
            job.precheck()
            try:
                state=job.attempt(tabs['xm'])
                until=time.monotonic()+20
                while state=='waiting' and time.monotonic()<until:
                    time.sleep(.2);state=job.advance(tabs['xm'])
                message='not stopped: '+str(state)
            except w.order.StopOrder as e:message=str(e)
            stats=c.evaluate(tabs['xm'],'window.stats')
            ok=words in message and stats['submit']==0 and not w.order.LOCK.exists()
            print('ok  ' if ok else 'FAIL',name,'|',message,stats,flush=True)
            return ok
        finally:
            c.dispose();srv.shutdown()

if __name__=='__main__':
    kind=sys.argv[1] if len(sys.argv)>1 else 'auto'
    picked=[c for c in CASES if len(sys.argv)<3 or c[0]==sys.argv[2]]
    results=[]
    for case in picked:
        with TemporaryDirectory() as d:
            # The page origin differs per case, so patch the script for this one only.
            real=r.LocalOnly.__init__
            def init(self,server,folder,k):
                real(self,server,folder,k)
                w.order.JS=self.base.replace(r.ORIGIN,self.here)
            r.LocalOnly.base=w.order.JS
            with patch.object(r.LocalOnly,'__init__',init),patch.object(w.order,'JS',w.order.JS),patch.object(w.order,'LOCK',Path(d)/'lock'):
                results.append(check(kind,case))
    if not all(results):raise SystemExit(1)
