"""No network, no real clicks, no real locks, no notifications."""
import tempfile,unittest
from unittest.mock import Mock,patch
import watch as w
import rules
from copy import deepcopy
from pathlib import Path
S=w.Signal

def bmodel():
    return dict(success=True,code=0,id=1008877,name=rules.TITLE,labels=[
        dict(id=1045642,name=' 2026-12-26',start=1798250400,rows=[
            dict(id=2001189,desc=' 普通票',price=10800,status='已售罄',
                 start='2026-12-17 19:00:00',end='2026-12-25 23:59:59')]),
        dict(id=1045643,name='2026-12-27',start=1798336800,rows=[
            dict(id=2001190,desc=' 普通票',price=10800,status='已售罄',
                 start='2026-12-17 19:00:00',end='2026-12-25 23:59:59')])])

class Exact(unittest.TestCase):
    def test_not_a_second_day(self):
        self.assertEqual(w.b_status(bmodel())[0],S.CLOSED)
        d=bmodel()
        d['labels'][0]['rows'][0]['status']='可购买'
        self.assertEqual(w.b_status(d)[0],S.LABEL)
        self.assertEqual(w.b_status(d,27)[0],S.CLOSED)
    def test_distinct_27_screen_and_ticket(self):
        d=bmodel()
        d['labels'][1]['rows'][0]['status']='有票'
        self.assertEqual(w.b_status(d,27)[0],S.LABEL)
        self.assertEqual(w.b_status(d,26)[0],S.CLOSED)
        for field in ('id','name','start'):
            copied=deepcopy(d)
            copied['labels'][1][field]=None
            self.assertEqual(w.b_status(copied,27)[0],S.UNKNOWN)
        for field in ('desc','id','price'):
            copied=deepcopy(d)
            copied['labels'][1]['rows'][0][field]=None
            self.assertEqual(w.b_status(copied,27)[0],S.UNKNOWN)
    def test_changed_sales_window(self):
        d=bmodel()
        d['labels'][0]['rows'][0]['start']='2026-12-22 19:00:00'
        self.assertIn('2026-12-22',w.b_status(d)[2])
    def test_b_wrong_day_duplicate_and_price(self):
        for attr in ['id','desc','price']:
            d=bmodel()
            d['labels'][0]['rows'][0][attr]=0
            self.assertEqual(w.b_status(d)[0],S.UNKNOWN)
        d=bmodel()
        d['labels'].append(deepcopy(d['labels'][0]))
        self.assertEqual(w.b_status(d)[0],S.UNKNOWN)
        for field in ['id','name','start']:
            d=bmodel()
            d['labels'][0][field]=0
            self.assertEqual(w.b_status(d)[0],S.UNKNOWN)
    def test_stall_announcement_ignored(self):
        d={'list':list(rules.KNOWN.items())+[['/w/89.do','CP33二次申摊规则']]}
        self.assertEqual(w.channel('feed',d)[1],'')
        d['list'].insert(0,['/w/19.do','第二波门票开售公告'])
        self.assertIn('第二波',w.channel('feed',d)[1])
    def test_entry_only(self):
        self.assertFalse(w.channel('qgm',dict(label='立即购买',price='¥108.00',disabled=False))[1])
        self.assertFalse(w.channel('trip',dict(label='立即前往APP购票'))[1])
        self.assertFalse(w.channel('cpp',dict(label='app'))[1])
    def test_url(self):
        for k,url in w.URL.items():
            self.assertTrue(w.allowed(k,url))
            self.assertFalse(w.allowed(k,url.replace('https','http')))
        self.assertFalse(w.allowed('b',w.URL['b']+'&id=123'))
        self.assertFalse(w.allowed('xm',w.URL['xm']+'0'))

class Worker(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path=Path(self.tmp.name)
        for obj,prop,value in [(w,'log',Mock()),(w,'update',Mock()),(w,'popup',Mock(return_value=True)),
            (w,'STOP',path/'STOP'),(w,'OLD',path/'legacy'),(w.order,'LOCK',path/'used')]:
            p=patch.object(obj,prop,value)
            p.start()
            self.addCleanup(p.stop)
        self.c=Mock()
        self.c.info.side_effect=lambda k:{'url':w.URL[k]}
        self.c.health.return_value=dict(connected=True,runtime='cp33-local',isolated=True)
        self.r=w.Live(self.c,{k:k for k in w.URL},True,path/'state.sqlite')
        self.addCleanup(self.r.db.close)
        self.r.od.precheck=Mock()
        self.r.od.attempt=Mock(return_value='pending')
        self.r.x_ready=self.r.x_orders=w.time.time()
        self.r.od.reference='a'*64
        self.r.od.day=26
        self.r.x_refresh=w.time.time()+90
        self.d=dict(state='entry',stamp=2,hidden=True,idle=True,kind='buy',preset=True)
        self.r.xread=Mock(return_value=self.d)
    def test_login(self):
        self.c.info.side_effect=lambda k:{'url':'https://m.ecom.mgtv.com/login'}
        with self.assertRaises(w.Pause): self.r.ordercheck()
        self.r.od.attempt.assert_not_called()
    def test_guide_waits_for_local_confirmation(self):
        import threading
        gate=self.r.authorization=threading.Event()
        self.r.xmstep(self.d)
        self.r.save()
        self.assertFalse(self.r.state['submit_enabled'])
        self.assertTrue(self.r.state['setup_pending'])
        self.assertEqual(self.r.state['setup_step'],'ready')
        self.r.od.attempt.assert_not_called()
        gate.set()
        self.r.xmstep(self.d)
        self.r.od.attempt.assert_called_once()
    def test_guide_missing_information_and_restart(self):
        self.r.x_orders=0
        self.assertEqual(self.r.setup_step(),'login')
        self.r.x_orders=w.time.time()
        self.r.od.reference=''
        self.assertEqual(self.r.setup_step(),'viewer')
        w.order.LOCK.touch()
        self.assertEqual(self.r.setup_step(),'locked')
        self.assertFalse(self.r.acquire(self.d))
    def test_loading_orders_second_read_is_local_only(self):
        with patch.object(w.time,'time',return_value=123):
            self.r.reopened['orders']=423
            self.r.issue('orders','订单状态待核验')
            self.assertEqual(self.r.next['orders'],128)
            self.assertEqual(self.r.x_orders,0)
        with patch.object(w.time,'time',return_value=128),patch.object(self.r,'ordercheck') as check:
            self.r.schedule('orders')
            check.assert_called_once_with(refresh=False)
        self.r.od.attempt.assert_not_called()
    def test_bili_full_day_interval(self):
        self.r.started['b']=650
        with patch.object(w.time,'time',return_value=650.2):
            self.r.bstep(bmodel())
        self.assertAlmostEqual(self.r.next['b'],650.89)
        self.assertEqual(self.r.state['sources']['b']['target_s'],.89)
    def test_intermittent_missing_bili_screen_is_quiet(self):
        dropped=bmodel()
        dropped['labels']=[]
        duplicated=bmodel()
        duplicated['labels'].append(deepcopy(duplicated['labels'][0]))
        for bad in (dropped,duplicated,dropped,duplicated):
            self.r.bstep(bmodel())
            self.r.bstep(bad)
        w.popup.assert_not_called()
        self.assertEqual(self.r.state['sources']['b']['count'],4)
        self.assertIn('已售罄',self.r.state['sources']['b']['text'])
        for _ in range(5):self.r.bstep(dropped)
        w.popup.assert_not_called()
        d=bmodel()
        d['labels'][0]['rows'][0]['status']='在售'
        self.r.bstep(d)
        self.assertEqual(w.popup.call_count,1)
        self.assertIn('在售',w.popup.call_args.args[0])
    def test_stale_product_must_be_reloaded(self):
        self.d['age']=w.XM_ENTRY_MAX_AGE+1
        self.assertFalse(self.r.acquire(self.d))
        self.r.od.attempt.assert_not_called()
        new={**self.d,'stamp':321,'age':0}
        self.r.xmload=Mock(return_value=new)
        self.assertEqual(self.r.read_xm(),new)
        self.r.xmload.assert_called_once()
    def test_read_only_renews_an_idle_buy_entry(self):
        self.r.submit=False
        self.r.x_old=self.d['stamp']
        self.r.x_refresh=0
        self.r.xmload=Mock(return_value={**self.d,'stamp':444})
        self.assertEqual(self.r.read_xm()['stamp'],444)
        self.r.od.attempt.assert_not_called()
    def test_gone_or_covered_requires_different_page_before_retry(self):
        self.r.od.attempt.return_value='obstructed'
        self.r.xmstep(self.d)
        self.assertFalse(self.r.held)
        self.assertIn('遮挡',self.r.state['sources']['xm']['text'])
        self.assertFalse(self.r.acquire(self.d))
        self.r.xmload=Mock(return_value={**self.d,'stamp':445})
        self.assertEqual(self.r.read_xm()['stamp'],445)
        self.r.od.attempt.assert_called_once()
        w.popup.assert_not_called()
    def test_reload_never_discards_an_active_picker(self):
        self.r.extra['reopen']=self.d['stamp']
        self.d.update(state='panel',day='selected',idle=False,date=27)
        self.r.xmload=Mock()
        self.assertEqual(self.r.read_xm(),self.d)
        self.r.xmload.assert_not_called()
    def test_no_refresh_after_order_lock(self):
        self.d['age']=900
        w.order.LOCK.touch()
        self.r.xmload=Mock()
        self.r.read_xm()
        self.r.xmload.assert_not_called()
    def test_hidden_notice_awaits_approval_and_is_acknowledged_once(self):
        import threading
        self.d.update(state='notice',kind='',idle=False)
        self.r.authorization=threading.Event()
        self.r.xmstep(self.d)
        self.c.evaluate.assert_not_called()
        self.r.authorization.set()
        self.c.evaluate.return_value={'state':'acknowledged'}
        self.r.xmstep(self.d)
        self.c.evaluate.assert_called_once()
        with self.assertRaises(w.Pause):self.r.xmstep(self.d)
        self.c.evaluate.assert_called_once()
        self.r.od.attempt.assert_not_called()
        w.popup.assert_not_called()
    def test_obstruction_not_treated_as_sold_out(self):
        self.c.evaluate.return_value={**self.d,'state':'obstructed'}
        with self.assertRaisesRegex(w.Pause,'库存未知'):w.Live.xread(self.r)
        self.r.od.attempt.assert_not_called()
    def test_rechecking_same_document_does_not_reset_freshness(self):
        self.r.submit=False
        self.r.xmstep(self.d)
        first=self.r.state['sources']['xm']['last_ok_epoch']
        self.r.xmstep(self.d)
        self.assertEqual(self.r.state['sources']['xm']['last_ok_epoch'],first)
    def test_false_entry(self):
        self.d.update(state='no_store',kind='delisted')
        self.r.xmstep()
        self.r.od.attempt.assert_not_called()
        self.assertFalse(self.r.od.reference)
    def test_no_default_buyer(self):
        self.d['preset']=False
        self.r.xmstep()
        self.r.od.attempt.assert_not_called()
        w.popup.assert_not_called()
    def test_active(self):
        for field in ('hidden','idle','preset'):
            self.assertFalse(self.r.acquire({**self.d,field:False}))
        self.r.od.attempt.assert_not_called()
    def test_immutable_scope(self):
        self.r.submit=False
        self.r.xmstep()
        self.r.od.attempt.assert_not_called()
    def test_only_one(self):
        self.r.xmstep()
        self.assertFalse(self.r.end_now)
        self.assertTrue(self.r.tracking)
        self.assertEqual(self.r.state['checkout'],'pending')
        self.assertIn('待付款',self.r.state['orders'])
        self.assertTrue(w.popup.call_args.kwargs['urgent'])
        self.assertFalse(self.r.acquire(self.d))
        self.r.od.attempt.assert_called_once_with('xm')
    def test_changed_between_reads(self):
        self.r.xread.side_effect=[self.d,{**self.d,'stamp':3}]
        self.r.xmstep()
        self.r.od.attempt.assert_not_called()
    def test_unclear(self):
        def click(t):
            w.order.LOCK.touch()
            raise w.order.StopOrder('mock')
        self.r.od.attempt.side_effect=click
        self.r.xmstep()
        self.assertFalse(self.r.end_now)
        self.assertTrue(self.r.tracking)
        self.assertFalse(self.r.acquire(self.d))
        self.assertNotIn('已核实',self.r.state['orders'])
        self.r.od.attempt.assert_called_once()
        self.r.od.js=Mock(return_value='empty')
        self.r.od.refresh=Mock(side_effect=['empty','empty','pending','pending','paid'])
        self.c.evaluate.return_value=True
        for expected in ('checking','checking','pending','pending','paid'):
            self.r.poll_receipt()
            self.assertEqual(self.r.state['checkout'],expected)
            self.assertFalse(self.r.acquire(self.d))
        self.assertTrue(self.r.end_now)
        self.r.od.attempt.assert_called_once()
        self.assertEqual(sum('已在小芒订单列表核实' in call.args[0] for call in w.popup.call_args_list),1)
    def test_late_confirmation_does_not_reopen(self):
        self.r.od.attempt.return_value='waiting'
        self.r.od.advance=Mock(side_effect=['waiting','pending'])
        self.r.xmstep()
        self.assertTrue(self.r.continuing)
        self.r.schedule('xm')
        self.r.schedule('xm')
        self.assertTrue(self.r.tracking)
        self.r.od.attempt.assert_called_once()
        self.assertEqual(self.r.od.advance.call_count,2)
    def test_restart_locks_out_purchases(self):
        w.order.LOCK.touch()
        self.r.od.js=Mock(return_value='empty')
        self.r.od.refresh=Mock(side_effect=['pending','closed'])
        self.c.evaluate.return_value=True
        def skip(_):
            self.r.receipt_at=0
            self.r.check()
        with patch.object(self.r,'wait',side_effect=skip):
            self.r.run()
        self.assertEqual(self.r.state['checkout'],'closed')
        self.r.od.attempt.assert_not_called()
        self.c.new_tab.assert_not_called()
        self.c.close_tab.assert_not_called()
    def test_cashier_does_not_prove_order(self):
        self.r.checkout_progress('cashier')
        self.r.follow_order('empty')
        self.assertEqual(self.r.state['checkout'],'checking')
        self.assertNotIn('已核实',self.r.state['orders'])
        w.popup.assert_not_called()
    def test_all_channels_only_confirmed_stock(self):
        for k in ('cpp','trip','qgm'):
            base=dict(label='立即购买',price='¥108.00',disabled=False)
            self.r.other(k,base)
            row=dict(tier='普通票',date='2026-12-26',fen=10800,status='有票')
            for field,value in [('tier','贵宾票'),('date','2026-12-28'),('fen',10900),('status','未开售'),('status','即将开售'),('status','售罄')]:
                self.r.other(k,dict(base,stock={**row,field:value}))
            w.popup.assert_not_called()
            for _ in range(3):self.r.other(k,dict(base,stock=row))
            w.popup.assert_called_once()
            self.assertIn('有票',w.popup.call_args.args[0])
            self.r.other(k,dict(base,stock={**row,'status':'已售罄'}))
            self.r.other(k,dict(base,stock=row))
            self.assertEqual(w.popup.call_count,2)
            w.popup.reset_mock()
    def test_nonstock_is_silent_even_if_repeated(self):
        self.r.other('feed',dict(list=[['/w/123.do','二次开票公告']]))
        for _ in range(4):
            for status in ['未开售','即将开售','已售罄','待核对']:
                d=bmodel()
                d['labels'][0]['rows'][0]['status']=status
                self.r.bstep(d)
            self.r.issue('xm','小芒需要本人核验',True)
        for tag in ['xstop','cashier','verify-order','orders-used','exception','change-b','xm-check_entry','xm-check_schedule','b-check_schedule','unknown']:
            self.r.alert(tag,'模拟测试')
        self.assertEqual(self.r.state['last_alert'],'暂无')
        w.popup.assert_not_called()
    def test_xm_only_selected_day_can_popup(self):
        self.r.submit=False
        self.r.xmstep()
        self.d.update(state='panel',idle=False,day='possible')
        self.r.xmstep()
        w.popup.assert_not_called()
        self.d.update(day='selected',date=27)
        self.r.xmstep()
        self.r.xmstep()
        w.popup.assert_called_once()
        self.assertIn('27 日',w.popup.call_args.args[0])
    def test_27_bili_available_with_missing_26(self):
        d=bmodel()
        d['labels']=d['labels'][1:]
        d['labels'][0]['rows'][0]['status']='在售'
        self.r.read_b=Mock(return_value=d)
        self.r.bstep()
        self.r.read_b.assert_called_once()
        w.popup.assert_called_once()
        self.assertIn('27 日在售',w.popup.call_args.args[0])
        self.assertNotIn('26 日在售',w.popup.call_args.args[0])
    def test_both_available_single_notification(self):
        d=bmodel()
        for s in d['labels']:s['rows'][0]['status']='可购买'
        self.r.bstep(d)
        self.r.bstep(d)
        w.popup.assert_called_once()
        for n in ('26 日','27 日'):self.assertIn(n,w.popup.call_args.args[0])
    def test_both_dates_on_other_sites(self):
        row=dict(tier='普通票',fen=10800,status='有票')
        for k in ('trip','cpp','qgm'):
            a,b=dict(row,date='2026-12-26'),dict(row,date='2026-12-27')
            self.r.other(k,dict(label='app',stocks=[dict(a,status='售罄'),b]))
            self.r.other(k,dict(label='app',stocks=[b]))
            w.popup.assert_called_once()
            self.assertIn('27 日有票',w.popup.call_args.args[0])
            self.r.other(k,dict(label='app',stocks=[a,b]))
            self.assertEqual(w.popup.call_count,2)
            w.popup.reset_mock()
    def test_lock_survives_day27_restart(self):
        w.order.LOCK.write_text('day=27 one attempt only')
        other=w.order.Order(self.c,Mock(),Mock(),orders_tab='orders',viewer_tab='viewer',days=(26,27))
        self.assertEqual(other.day,27)
        with self.assertRaises(w.order.StopOrder):other.attempt('xm')
        self.c.evaluate.return_value='pending:26'
        self.assertEqual(other.js('orders','receipt'),'mismatch')
        self.c.evaluate.return_value='pending:27'
        self.assertEqual(other.js('orders','receipt'),'pending')
        self.r.od.day=27
        self.r.follow_order('pending')
        self.assertIn('27 日',self.r.state['orders'])
        self.assertIn('27 日',w.popup.call_args.args[0])
        self.assertFalse(self.r.acquire(self.d))
    def test_front_order_and_verification_are_never_reloaded(self):
        self.r.follow_order()
        self.r.od.js=Mock(return_value='blocked')
        self.r.od.refresh=Mock()
        self.r.poll_receipt()
        self.r.od.js.return_value='empty'
        self.c.evaluate.return_value=False
        self.r.poll_receipt()
        self.r.od.refresh.assert_not_called()
        self.r.od.attempt.assert_not_called()
        self.assertTrue(self.r.tracking)
    def test_old_order(self):
        w.order.LOCK.touch()
        self.r.xmstep()
        self.r.od.attempt.assert_not_called()
    def test_old_stop_and_new_stop(self):
        for flag in [w.OLD,w.STOP]:
            flag.touch()
            with self.assertRaises(w.Done):self.r.acquire(self.d)
            flag.unlink()
        self.r.od.attempt.assert_not_called()
    def test_stale_precheck(self):
        self.r.x_orders=0
        self.r.xmstep()
        self.r.od.attempt.assert_not_called()
    def test_one_b_notification_only(self):
        d=bmodel()
        d['labels'][0]['rows'][0]['status']='在售'
        self.c.evaluate.return_value=d
        self.r.bstep()
        self.r.bstep()
        w.popup.assert_called_once()
        self.r.od.attempt.assert_not_called()
        self.assertFalse(self.r.db.pending(int(w.time.time())))
    def test_refuse_unbound(self):
        self.c.health.return_value={'connected':True,'isolated':False,'runtime':'other'}
        with self.assertRaises(w.BadRead):self.r.cycle('xm')
        self.r.od.attempt.assert_not_called()
    def test_rate_limit(self):
        self.c.evaluate.return_value={'http':429}
        with self.assertRaises(w.Pause):self.r.bstep()
        self.assertEqual(self.r.next['b'],float('inf'))
        self.r.od.attempt.assert_not_called()
    def test_xm_rate_limit(self):
        self.c.evaluate.return_value=dict(state='loading',limited=True,stamp=150)
        with self.assertRaises(w.Pause):w.Live.xread(self.r)
        self.assertEqual(self.r.next['xm'],float('inf'))
        self.r.od.attempt.assert_not_called()
    def test_xm_schedule_after_loading(self):
        self.d.update(state='no_store',kind='delisted')
        self.r.started['xm']=400
        with patch.object(w.time,'time',return_value=403):
            self.r.xmstep()
            self.assertEqual(self.r.x_refresh,403.5)
            self.assertLess(self.r.next['xm'],self.r.x_refresh)
        self.r.od.attempt.assert_not_called()
    def test_quick_navigation_counts_toward_interval(self):
        self.d.update(state='no_store',kind='delisted')
        self.r.started['xm']=400
        with patch.object(w.time,'time',return_value=400.3):
            self.r.xmstep()
            self.assertEqual(self.r.x_refresh,401)
        self.r.od.attempt.assert_not_called()
    def test_explicit_server_cache(self):
        d=bmodel()
        d['freshFor']=7
        with patch.object(w.time,'time',return_value=123):
            self.r.bstep(d)
        self.assertGreaterEqual(self.r.next['b'],130)
    def test_stale_entry_never_triggers_repeated_viewer_checks(self):
        self.r.od.reference=''
        self.r.od.precheck.side_effect=w.order.StopOrder('missing preset')
        self.r.xmstep()
        self.r.xmstep()
        self.r.od.precheck.assert_called_once()
        self.r.od.attempt.assert_not_called()
    def test_reset_on_relist(self):
        self.r.od.reference=''
        self.r.x_ready=0
        self.r.od.precheck.side_effect=lambda:setattr(self.r.od,'reference','b'*64)
        self.r.xmstep()
        self.r.od.precheck.assert_called_once()
        self.r.od.attempt.assert_called_once()
if __name__=='__main__':unittest.main()
