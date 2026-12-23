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
    def test_preset_change_requires_new_authorization(self):
        r=self.r
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.reference=''
        r.od.refresh=Mock(side_effect=['a'*64,'empty','b'*64])
        r.prepare(self.d)
        self.assertEqual(r.od.session_viewer,'a'*64)
        r.prepare(dict(self.d,kind='delisted'))
        self.assertEqual(r.od.reference,'')
        self.assertIn('预选人已变化',r.prepare(self.d))
        self.assertFalse(r.enabled())
        self.assertFalse(r.acquire(self.d))
        self.assertEqual(r.od.session_viewer,'a'*64)
        r.od.attempt.assert_not_called()
        r.save()
        self.assertNotIn('a'*64,str(r.state))
        self.assertNotIn('b'*64,str(r.state))
    def test_same_preset_recovers_after_listing_reopens(self):
        r=self.r
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(side_effect=['a'*64,'empty','a'*64,'empty'])
        r.od.reference=''
        r.prepare(self.d)
        r.prepare(dict(self.d,kind='delisted'))
        r.prepare(self.d)
        self.assertEqual(r.setup_step(),'ready')
        self.assertTrue(r.enabled())
    def test_public_channels_do_not_request_login(self):
        for key,url in [('trip','https://passport.ctrip.com/'),('qgm','https://web.qigumi.com/login')]:
            self.c.info.side_effect=lambda _:{'url':url}
            with self.assertRaisesRegex(w.Pause,'无需在本程序登录'):self.r.ensure(key)
        self.c.navigate.assert_not_called()
        w.popup.assert_not_called()
    def test_organizer_is_news_only_even_if_bad_data_mentions_stock(self):
        row={'date':'2026-12-26','tier':'普通票','fen':10800,'status':'有票'}
        for flag in (True,False):
            self.r.other('organizer',{'verified':flag,'stock':row})
            item=self.r.state['sources']['organizer']
            self.assertNotEqual(item['state'],'positive')
            self.assertIs(item['verified'],flag)
            self.assertEqual(item['link'],w.bulletin.URL)
            self.assertGreater(self.r.next['organizer']-w.time.time(),1798)
        self.r.issue('organizer','无法读取')
        self.assertGreater(self.r.next['organizer']-w.time.time(),1798)
        self.assertNotIn('verified',self.r.state['sources']['organizer'])
        w.popup.assert_not_called()
        self.r.od.attempt.assert_not_called()
        self.c.navigate.assert_not_called()
    def test_organizer_failure_never_opens_a_browser_tab(self):
        self.r.issue('organizer','页面不可用')
        self.r.background_page=Mock()
        self.r.pool=Mock()
        self.r.schedule('organizer')
        self.r.background_page.assert_not_called()
        self.r.pool.submit.assert_called_once_with(self.r.pull,'organizer')
        with patch.object(w.bulletin,'read',side_effect=ValueError('unknown')):
            with self.assertRaises(w.BadRead):self.r.pull('organizer')
        w.popup.assert_not_called()
    def test_portals_cannot_report_inventory_and_do_not_use_browser_tabs(self):
        fake=dict(date='2026-12-27',tier='普通票',fen=10800,status='有票')
        public={'returns':dict(ident='5379351592046077',published='12-23 18:13',summary='回流说明'),
                'wechat':dict(verified=True),'release':dict(version='1.0.6')}
        for k,result in public.items():
            with self.subTest(k=k):
                r=self.r
                r.other(k,dict(result,stocks=[fake]))
                self.assertGreaterEqual(r.next[k]-w.time.time(),w.daily(k)-1)
                if k=='release':
                    self.assertEqual(r.state['update_version'],'1.0.6')
                    self.assertNotIn(k,r.state['sources'])
                else:
                    v=r.state['sources'][k]
                    self.assertEqual(v['state'],'limited')
                    self.assertNotIn('days',v)
                    self.assertEqual(v['link'],w.trip_portal.URL if k=='wechat' else
                                     'https://www.sina.cn/news/detail/5379351592046077.html')
                r.issue(k,'网络不可用')
                r.background_page=Mock()
                r.pool=Mock()
                r.schedule(k)
                r.background_page.assert_not_called()
                r.pool.submit.assert_called_once_with(r.pull,k)
        self.r.od.attempt.assert_not_called()
        self.c.evaluate.assert_not_called()
        w.popup.assert_not_called()

    def test_incomplete_or_unverified_public_sources_never_turn_green(self):
        for k,module in [('returns',w.organizer_feed),('release',w.release_check),('wechat',w.trip_portal)]:
            with patch.object(module,'read',side_effect=ValueError('untrusted')):
                with self.assertRaises(w.BadRead):self.r.pull(k)
        with self.assertRaises(w.BadRead):self.r.other('wechat',dict(verified=False))
        with self.assertRaises(ValueError):self.r.other('returns',dict(ident='https://example.org'))
        w.popup.assert_not_called()

    def test_announcement_price_and_schedule_do_not_mean_available(self):
        r=self.r
        r.other('feed',dict(list=[],empty=True))
        self.assertIn('暂无公告',r.state['sources']['feed']['text'])
        r.other('cpp',dict(label='app',ticketPriceFen=10800,stocks=[]))
        self.assertIn('108 元',r.state['sources']['cpp']['text'])
        self.assertEqual(r.state['sources']['cpp']['stock_pages'],0)
        with self.assertRaisesRegex(w.BadRead,'票档加载失败'):
            r.other('trip',dict(error='service',scheduleVerified=True,stocks=[
                dict(date='2026-12-26',tier='普通票',fen=10800,status='有票')]))
        self.assertNotIn('trip',r.state['sources'])
        self.r.od.attempt.assert_not_called()
        w.popup.assert_not_called()

    def test_late_second_day_rings_for_new_day_only(self):
        self.other_snapshot('trip',810,(26,'有票'))
        self.other_snapshot('trip',810,(26,'有票'),(27,'有票'))
        self.other_snapshot('trip',811,(26,'有票'),(27,'有票'))
        self.assertEqual(w.popup.call_count,2)
        self.assertIn('26 日有票',w.popup.call_args_list[0].args[0])
        self.assertIn('27 日有票',w.popup.call_args_list[1].args[0])
        self.assertNotIn('26 日',w.popup.call_args_list[1].args[0])
    def test_missing_doc_id_never_counts_as_fresh_evidence(self):
        page=dict(label='立即购买',age=100,stamp=21,stocks=[])
        bogus=dict(label='立即购买',stocks=[dict(date='2026-12-27',tier='普通票',fen=10800,status='有票')])
        self.r.wait=Mock()
        self.r.read=Mock(side_effect=[page,bogus,bogus])
        for _ in range(2):
            with self.assertRaisesRegex(w.BadRead,'加载标识'):self.r.other('qgm')
        self.c.navigate.assert_called_once()
        self.assertNotIn('qgm',self.r.state['sources'])
        w.popup.assert_not_called()
    def test_expired_error_is_rechecked_on_a_fresh_page(self):
        stale=dict(stamp=4,age=80,error='service')
        fresh=dict(stamp=5,age=6,label='立即前往APP购票',stocks=[])
        self.r.wait=Mock()
        self.r.read=Mock(side_effect=[stale,stale,fresh])
        self.r.other('trip')
        self.c.navigate.assert_called_once_with('trip',w.URL['trip'])
        self.assertEqual(self.r.state['sources']['trip']['count'],1)
        self.assertEqual(self.r.page_stamp['trip'],5)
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
    def test_restored_listing_waits_locally_for_preset(self):
        import threading
        r=self.r
        r.authorization=threading.Event()
        r.x_old=1
        d=dict(self.d,state='no_store',kind='next_round',age=0)
        self.c.evaluate.side_effect=[dict(d,preset=False),dict(d,preset=False),d]
        with patch.object(r,'wait') as wait:
            r.xmstep(w.Live.xread(r,old=1))
        self.assertEqual(wait.call_count,2)
        self.assertEqual(r.setup_step(),'ready')
        self.c.navigate.assert_not_called()
        r.od.precheck.assert_not_called()
        r.od.attempt.assert_not_called()

    def test_persistent_missing_preset_expires_and_blocks_order(self):
        r=self.r
        d=dict(self.d,preset=False)
        self.c.evaluate.return_value=d
        with patch.object(w.time,'monotonic',side_effect=[100,100,102]),patch.object(r,'wait') as wait:
            result=w.Live.xread(r,old=1)
        wait.assert_called_once()
        r.xmstep(result)
        self.assertEqual(r.setup_step(),'viewer')
        self.assertEqual(r.od.reference,'')
        self.assertFalse(r.acquire(result))
        r.od.attempt.assert_not_called()

    def test_missing_badge_preserves_failed_check_cooldown(self):
        r=self.r
        r.od.reference=''
        r.od.precheck.side_effect=w.order.StopOrder('cannot check')
        r.prepare(self.d)
        until=r.x_ready
        self.assertLess(until,0)
        r.prepare(dict(self.d,preset=False))
        r.prepare(self.d)
        self.assertEqual(r.x_ready,until)
        r.od.precheck.assert_called_once()

    def test_login_redirect_invalidates_both_checks_not_the_bound_viewer(self):
        r=self.r
        r.od.session_viewer=r.od.reference
        self.c.info.side_effect=lambda k:{'url':'https://m.ecom.mgtv.com/login'}
        with self.assertRaises(w.LoginRequired) as login:r.ensure('guideRoute')
        r.issue('xm',login.exception,True)
        self.assertEqual(r.setup_step(),'login')
        self.assertEqual(r.od.reference,'')
        self.assertEqual(r.od.session_viewer,'a'*64)
        self.assertEqual((r.x_ready,r.x_orders),(0,0))
        r.xmstep(self.d)
        self.assertEqual(r.setup_step(),'login')
        self.c.info.side_effect=lambda k:{'url':w.URL[k]}
        r.x_orders=w.time.time()
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(return_value='b'*64)
        r.xmstep(self.d)
        self.assertEqual(r.setup_step(),'locked')
        self.assertFalse(r.enabled())
        r.od.attempt.assert_not_called()

    def test_delayed_preset_cannot_mask_login_or_restriction(self):
        for result,exc in ((dict(self.d,state='login'),w.LoginRequired),(dict(self.d,limited=True),w.Pause)):
            self.c.evaluate.side_effect=[dict(self.d,preset=False),result]
            with patch.object(self.r,'wait'),self.assertRaises(exc):w.Live.xread(self.r,old=1)
            self.r.od.attempt.assert_not_called()

    def test_guide_manual_recheck_rejects_different_viewer(self):
        import threading
        r=self.r
        r.authorization=threading.Event()
        r.od.session_viewer=r.od.reference
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(return_value='b'*64)
        r.save()
        before=r.state['setup_revision']
        r.recheck_setup()
        self.assertEqual(r.state['setup_step'],'viewer')
        self.assertEqual(r.state['setup_rechecks'],1)
        self.assertGreater(r.state['setup_revision'],before)
        r.xmstep(self.d)
        r.save()
        self.assertEqual(r.state['setup_step'],'locked')
        self.assertFalse(r.state['setup_pending'])
        self.assertFalse(r.enabled())
        r.od.attempt.assert_not_called()

    def test_recheck_does_not_unblock_access_or_reset_approved_user(self):
        import threading
        r=self.r
        r.authorization=threading.Event()
        r.next['xm']=float('inf')
        r.recheck_setup()
        self.assertEqual(r.next['xm'],float('inf'))
        r.od.reference='a'*64
        r.x_ready=w.time.time()
        r.authorization.set()
        r.recheck_setup()
        self.assertEqual(r.od.reference,'a'*64)
        self.assertEqual(r.state['setup_rechecks'],1)

    def test_guide_revision_changes_on_interruption_not_other_updates(self):
        import threading
        r=self.r
        r.authorization=threading.Event()
        r.save()
        rev=r.state['setup_revision']
        r.save()
        self.assertEqual(rev,r.state['setup_revision'])
        for transient in (dict(self.d,state='changed'),dict(self.d,state='panel',idle=False),None):
            if transient:r.xmstep(transient)
            else:r.issue('xm','页面加载中')
            r.save()
            self.assertEqual(r.state['setup_step'],'viewer')
            r.xmstep(self.d)
            r.save()
            self.assertEqual(r.state['setup_step'],'ready')
            self.assertGreater(r.state['setup_revision'],rev)
            rev=r.state['setup_revision']
        r.od.attempt.assert_not_called()

    def test_manual_tab_binding_and_diagnostic_persist_until_recheck(self):
        import threading
        r=self.r
        r.authorization=threading.Event()
        r.od.reference=''
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(side_effect=['viewerMultiple','a'*64,'empty'])
        r.od.viewer='missing-guideRoute'
        r.od.orders='missing-orders'
        msg=r.prepare(self.d)
        self.assertIn('多位观演人',msg)
        self.assertEqual(r.prepare(dict(self.d,preset=False)),msg)
        self.assertEqual(r.prepare(self.d),msg)
        r.od.refresh.assert_called_once_with('guideRoute','reference')
        r.recheck_setup()
        r.prepare(self.d)
        r.od.refresh.assert_called_with('orders','empty')
        self.assertEqual(r.setup_step(),'ready')
        self.assertFalse(r.check_problem)
        self.assertFalse(r.enabled())

    def test_incomplete_viewer_is_rechecked_only_locally(self):
        r=self.r
        self.c.evaluate.side_effect=['loading','loading','a'*64]
        with patch.object(w.order.time,'sleep'):
            self.assertEqual(r.od.js('guideRoute','reference',wait=8),'a'*64)
        self.c.navigate.assert_not_called()
        r.od.attempt.assert_not_called()

    def test_check_diagnostics_never_echo_page_text(self):
        r=self.r
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        for code,meaning in (('loading','完整显示'),('viewerFormat','格式'),('viewerUnset','没有保存'),
                             ('blocked','验证'),('unsafe sample','无法确认')):
            r.od.reference=''
            r.x_ready=0
            r.od.refresh=Mock(return_value=code)
            text=r.prepare(self.d)
            self.assertIn(meaning,text)
            self.assertNotIn('unsafe sample',text)
            self.assertEqual(r.setup_step(),'viewer')
            self.assertFalse(r.acquire(self.d))

    def test_orders_failure_is_not_reported_as_a_viewer_error(self):
        r=self.r
        r.od.reference=''
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(side_effect=['a'*64,'loading'])
        text=r.prepare(self.d)
        self.assertIn('订单页',text)
        self.assertEqual(r.state['orders'],text)
        self.assertEqual(r.setup_step(),'login')
        self.assertFalse(r.od.reference)
        self.assertFalse(r.acquire(self.d))

    def test_new_order_during_precheck_disables_submission(self):
        r=self.r
        r.od.reference=''
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(side_effect=['a'*64,'existing'])
        self.assertIn('订单列表非空',r.prepare(self.d))
        self.assertFalse(r.enabled())
        self.assertEqual(r.setup_step(),'locked')
        self.assertFalse(r.acquire(self.d))

    def test_precheck_login_is_reported_as_login(self):
        r=self.r
        r.od.reference=''
        r.od.precheck=w.order.Order.precheck.__get__(r.od)
        r.od.refresh=Mock(return_value='login')
        with self.assertRaises(w.LoginRequired) as err:r.prepare(self.d)
        r.issue('xm',err.exception,True)
        self.assertEqual(r.setup_step(),'login')
        self.assertIn('登录',r.state['orders'])

    def test_wait_for_background_and_strip_login_tracking(self):
        r=self.r
        self.c.info.side_effect=lambda k:{'url':w.URL[k]+'?from=login'}
        self.c.evaluate.side_effect=[None,None,100,101,'empty']
        with patch.object(w.order.time,'sleep'):
            self.assertEqual(r.od.refresh('orders','empty'),'empty')
        self.c.navigate.assert_called_once_with('orders',w.URL['orders'])

    def test_visible_or_changed_page_never_navigates(self):
        r=self.r
        self.c.evaluate.return_value=None
        with patch.object(w.order.time,'monotonic',side_effect=[0,2]):
            with self.assertRaisesRegex(w.order.CheckFailed,'预选页仍在前台'):
                r.od.refresh('guideRoute','reference')
        self.c.info.side_effect=lambda k:{'url':w.URL[k]+'/other'}
        with self.assertRaisesRegex(w.order.CheckFailed,'订单页已切换'):
            r.od.refresh('orders','empty')
        self.c.navigate.assert_not_called()

    def test_new_order_tab_also_used_for_receipt(self):
        r=self.r
        r.od.orders='old'
        r.od.js=Mock(return_value='empty')
        r.od.refresh=Mock(return_value='empty')
        self.c.evaluate.return_value=True
        with patch.object(r,'receipt_result') as result:r.poll_receipt()
        r.od.refresh.assert_called_once_with('orders','receipt')
        result.assert_called_once_with('empty')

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
    def test_sku_failures_are_specific_and_never_echo_page_data(self):
        cases={'blocked':'遮挡','ambiguous':'票档','price':'108 元','qty':'1 张',
               'uncertain':'回执','handoff':'选票按钮','other':'场次','unsafeNotice':'提示',
               'repeat':'重复点击','mismatch':'不符','login':'登录','viewer':'观演人',
               'foreign':'离开小芒','soldOut':'小芒提示库存不足，未能确认余票。请核对小芒页面。',
               'private-page-content':'无法识别当前选票状态'}
        for code,hint in cases.items():
            with self.subTest(code=code):
                od=w.order.Order(self.c,Mock(),Mock(),days=(26,27))
                od.reference='a'*64
                od.js=Mock(side_effect=['opened',code])
                with self.assertRaisesRegex(w.order.StopOrder,hint) as error:od.attempt('xm')
                self.assertNotIn('private-page-content',str(error.exception))
                with self.assertRaises(w.order.StopOrder):od.attempt('xm')
                self.assertEqual([call.args[1] for call in od.js.call_args_list],['open','sku'])
                self.assertFalse(w.order.LOCK.exists())
    def test_manual_stock_toast_preserves_original_and_never_starts_auto_checkout(self):
        r=self.r
        d={**self.d,'state':'panel','day':'unavailable','kind':'stockNotice','idle':False}
        r.xmstep(d)
        self.c.new_tab.assert_not_called()
        self.assertEqual(r.target,'xm')
        r.submit=False
        w.order.LOCK.touch()
        r.xmstep(d)
        self.c.new_tab.assert_not_called()
        w.order.LOCK.unlink()
        self.c.new_tab.return_value='observer'
        r.xmstep(d)
        r.xmstep(d)
        self.c.new_tab.assert_called_once_with(w.URL['xm'],background=True)
        self.assertEqual(r.target,'observer')
        self.c.close_tab.assert_not_called()
        self.c.navigate.assert_not_called()
        r.od.attempt.assert_not_called()
        w.popup.assert_not_called()

    def test_owned_stock_rejection_waits_for_new_document_and_rechecks_same_person(self):
        r=self.r
        r.od.attempt=w.order.Order.attempt.__get__(r.od)
        r.od.session_viewer=r.od.reference
        r.od.js=Mock(side_effect=['opened','chosen','stockRejected'])
        r.xmload=Mock(return_value={**self.d,'stamp':500})
        self.c.evaluate.return_value=True
        now=w.time.time()
        with patch.object(w.time,'time',return_value=now):
            self.assertTrue(r.acquire(self.d))
            self.assertFalse(r.held)
            self.assertEqual(r.state['checkout'],'')
            self.assertIn('库存不足',r.state['automatic'])
            self.assertEqual(r.next['xm'],now+30)
            self.assertEqual(r.od.stage,'')
            self.assertFalse(r.od.reference)
            self.assertEqual(r.od.session_viewer,'a'*64)
            self.assertIsNone(r.od.day)
            self.assertFalse(r.acquire(self.d))
            r.xread.return_value={**self.d,'state':'panel','day':'unavailable','kind':'stockRejected','idle':False}
            r.read_xm()
            r.xmload.assert_not_called()
        with patch.object(w.time,'time',return_value=now+31):
            self.assertEqual(r.read_xm()['stamp'],500)
            self.assertFalse(r.acquire({**self.d,'stamp':500}))
            r.xmload.assert_called_once()
        self.assertEqual([call.args[1] for call in r.od.js.call_args_list],['open','sku','review'])
        w.popup.assert_not_called()
        self.assertFalse(w.order.LOCK.exists())

    def test_stock_rejection_with_submit_record_can_only_check_orders(self):
        def response(t,action,**kwargs):
            if action=='open':return 'opened'
            w.order.LOCK.touch()
            return 'stockRejected'
        r=self.r
        r.od.attempt=w.order.Order.attempt.__get__(r.od)
        r.od.js=Mock(side_effect=response)
        self.assertTrue(r.acquire(self.d))
        self.assertTrue(r.tracking)
        self.assertTrue(w.order.LOCK.is_file())
        self.assertNotIn('reopen',r.extra)
        self.assertFalse(r.acquire(self.d))
        self.c.navigate.assert_not_called()

    def test_sku_uncertain_never_replays_or_submits(self):
        r=self.r
        r.od.attempt=w.order.Order.attempt.__get__(r.od)
        r.od.refresh=Mock()
        self.c.evaluate.side_effect=['opened',None]
        self.assertTrue(r.acquire(self.d))
        self.assertEqual(r.state['checkout'],'review-needed')
        self.assertIn('回执',r.state['automatic'])
        for _ in range(2):
            r.schedule('xm')
            self.assertFalse(r.acquire(self.d))
        self.assertEqual(self.c.evaluate.call_count,2)
        self.assertFalse(r.continuing)
        self.assertFalse(w.order.LOCK.exists())
        r.od.refresh.assert_not_called()
    def test_sku_loading_resumes_only_owned_stage_and_requires_review(self):
        r=self.r
        r.od.attempt=w.order.Order.attempt.__get__(r.od)
        r.od.js=Mock(side_effect=['opened','loading','chosen','viewer'])
        self.assertTrue(r.acquire(self.d))
        self.assertTrue(r.continuing)
        r.schedule('xm')
        r.schedule('xm')
        self.assertEqual(r.state['checkout'],'review-needed')
        self.assertFalse(r.acquire(self.d))
        self.assertFalse(w.order.LOCK.exists())
        self.assertEqual([call.args[1] for call in r.od.js.call_args_list],['open','sku','sku','review'])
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
    def test_entrance_before_late_booking_error(self):
        self.r.wait=Mock()
        self.r.read=Mock(side_effect=[dict(stamp=1,age=1,label='立即前往APP购票',stocks=[]),
                                      dict(stamp=1,age=3,error='service')])
        with self.assertRaisesRegex(w.BadRead,'系统繁忙'):self.r.other('trip')
        self.c.navigate.assert_not_called()
        w.popup.assert_not_called()
        self.assertNotIn('trip',self.r.state['sources'])
    def test_new_ticket_without_request_or_duplicate_read(self):
        self.r.wait=Mock()
        row=dict(date='2026-12-27',tier='普通票',fen=10800,status='有票')
        entrance=dict(stamp=21,age=3,label='立即购买',price='¥108.00',disabled=False,stocks=[])
        late=dict(entrance,age=4,stocks=[row])
        self.r.read=Mock(side_effect=[entrance,late,late])
        self.r.other('qgm')
        due=self.r.page_due['qgm']
        self.assertLessEqual(self.r.next['qgm']-w.time.time(),3.1)
        self.assertGreater(due-w.time.time(),55)
        self.assertEqual(self.r.state['sources']['qgm']['stock_pages'],0)
        self.r.other('qgm')
        self.r.other('qgm')
        self.r.save()
        self.assertEqual(self.r.state['next']['qgm'],round(due,3))
        self.assertEqual(self.r.state['sources']['qgm']['stock_pages'],1)
        self.assertEqual(self.r.state['sources']['qgm']['count'],1)
        self.c.navigate.assert_not_called()
        w.popup.assert_called_once()
    def test_render_at_refresh_boundary_not_discarded(self):
        self.r.wait=Mock()
        page=dict(stamp=12,age=4,label='立即购买',price='¥108.00',disabled=False,stocks=[])
        row=dict(date='2026-12-26',tier='普通票',fen=10800,status='有票')
        delayed=dict(page,age=60.2,stocks=[row])
        fresh=dict(page,stamp=13)
        self.r.read=Mock(side_effect=[page,delayed,delayed,fresh])
        self.r.other('qgm')
        self.r.page_due['qgm']=w.time.time()-.01
        self.r.other('qgm')
        self.c.navigate.assert_not_called()
        w.popup.assert_called_once()
        self.r.other('qgm')
        self.c.navigate.assert_called_once_with('qgm',w.URL['qgm'])
        w.popup.assert_called_once()
        self.assertEqual(self.r.state['sources']['qgm']['count'],2)
        self.assertEqual(self.r.state['sources']['qgm']['stock_pages'],1)
    def test_service_error_backs_off_and_fresh_page_recovers(self):
        self.r.wait=Mock()
        busy=dict(stamp=71,age=8,error='service')
        good=dict(stamp=72,age=7,label='立即前往APP购票',stocks=[])
        self.r.read=Mock(side_effect=[busy,busy,good])
        with self.assertRaises(w.BadRead):self.r.other('trip')
        self.r.issue('trip','系统繁忙')
        self.assertGreater(self.r.next['trip']-w.time.time(),59)
        self.assertEqual(self.r.state['sources']['trip']['count'],0)
        self.r.other('trip')
        self.c.navigate.assert_called_once_with('trip',w.URL['trip'])
        self.assertNotIn('trip',self.r.fail)
        self.assertEqual(self.r.state['sources']['trip']['state'],'limited')
        w.popup.assert_not_called()
    def test_observer_never_navigates_active_or_challenged_pages(self):
        self.r.read=Mock(side_effect=[dict(error='busy'),dict(error='challenge')])
        for k in ('qgm','trip'):
            with self.assertRaises(w.Pause):self.r.other(k)
        self.c.navigate.assert_not_called()
        w.popup.assert_not_called()
    def test_no_realert_for_an_old_page_after_resume(self):
        self.r.wait=Mock()
        page=dict(stamp=24,age=6,label='立即前往APP购票',stocks=[])
        old=dict(page,age=360,stocks=[dict(date='2026-12-27',tier='普通票',fen=10800,status='有票')])
        # The pre-navigation document may linger for a tick. Require a new timeOrigin.
        self.r.read=Mock(side_effect=[old,old,dict(page,stamp=25)])
        self.r.other('trip')
        self.c.navigate.assert_called_once()
        self.assertEqual(self.r.page_stamp['trip'],25)
        self.assertEqual(self.r.read.call_count,3)
        self.assertEqual(self.r.state['sources']['trip']['stock_pages'],0)
        w.popup.assert_not_called()
    def other_snapshot(self,k,stamp,*rows):
        page=(dict(label='立即购买',price='¥108.00',disabled=False) if k=='qgm'
              else dict(label='立即前往APP购票'))
        stocks=[dict(date=f'2026-12-{day}',tier='普通票',fen=10800,status=status)
                for day,status in rows]
        self.r.other(k,dict(page,stamp=stamp,stocks=stocks))
        self.r.od.attempt.assert_not_called()
        return self.r.state['sources'][k]
    def test_other_mixed_stock_retains_both_dates(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                r=self.other_snapshot(k,100,(26,'已售罄'),(27,'有票'))
                self.assertEqual(r['days'],{'26':'已售罄','27':'有票'})
                w.popup.assert_called_once()
                self.assertIn('27 日有票',w.popup.call_args.args[0])
                self.assertNotIn('26 日有票',w.popup.call_args.args[0])
                w.popup.reset_mock()
    def test_other_only_closed_is_reported_without_popup(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                r=self.other_snapshot(k,100,(26,'已售罄'))
                self.assertEqual(r['days'],{'26':'已售罄','27':'未知'})
                r=self.other_snapshot(k,101,(26,'已售罄'),(27,'已售罄'))
                self.assertEqual(r['days'],{'26':'已售罄','27':'已售罄'})
        w.popup.assert_not_called()
    def test_other_entry_only_does_not_claim_stock(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                r=self.other_snapshot(k,100)
                self.assertEqual(r['days'],{'26':'未知','27':'未知'})
        w.popup.assert_not_called()
    def test_other_late_stock_on_same_document_counts_one_read(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                self.assertEqual(self.other_snapshot(k,100)['count'],1)
                w.popup.assert_not_called()
                r=self.other_snapshot(k,100,(27,'有票'))
                self.assertEqual(r['days'],{'26':'未知','27':'有票'})
                self.assertEqual(r['count'],1)
                w.popup.assert_called_once()
                self.assertEqual(self.other_snapshot(k,101,(27,'有票'))['count'],2)
                w.popup.assert_called_once()
                self.assertIn('27 日有票',w.popup.call_args.args[0])
                w.popup.reset_mock()
    def test_other_conflicting_stock_is_unknown_and_silent(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                r=self.other_snapshot(k,100,(27,'有票'),(27,'已售罄'))
                self.assertEqual(r['days'],{'26':'未知','27':'未知'})
        w.popup.assert_not_called()
    def test_other_only_confirmed_closure_rearms_stock_popup(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                self.other_snapshot(k,100,(26,'有票'))
                w.popup.assert_called_once()
                w.popup.reset_mock()
                self.other_snapshot(k,101)
                self.other_snapshot(k,102,(26,'有票'),(26,'已售罄'))
                self.other_snapshot(k,103,(26,'有票'))
                self.other_snapshot(k,104,(26,'已售罄'))
                w.popup.assert_not_called()
                self.other_snapshot(k,105,(26,'有票'))
                w.popup.assert_called_once()
                self.other_snapshot(k,106,(26,'有票'))
                w.popup.assert_called_once()
                w.popup.reset_mock()
    def test_other_busy_service_is_not_a_successful_read(self):
        for k in ('qgm','trip'):
            with self.subTest(source=k):
                with self.assertRaisesRegex(w.BadRead,'系统繁忙'):
                    self.r.other(k,dict(error='service',stamp=100))
                self.assertEqual(self.r.state['sources'].get(k,{}).get('count',0),0)
        w.popup.assert_not_called()
        self.r.od.attempt.assert_not_called()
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
        self.c.evaluate.return_value={'http':429,'stamp':42}
        with patch.object(w.time,'time',return_value=1000):
            with self.assertRaises(w.Pause) as exc:self.r.bstep()
            self.r.issue('b',exc.exception,True)
            self.assertEqual(self.r.next['b'],1120)
            self.c.evaluate.reset_mock()
            self.assertTrue(self.r.read_b()['local'])
            self.c.evaluate.assert_not_called()
        self.r.od.attempt.assert_not_called()
        w.popup.assert_not_called()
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
