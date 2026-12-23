"""Bilibili pause and recovery with synthetic browser responses and an offline clock."""
import tempfile
import unittest
from copy import deepcopy
from email.utils import formatdate
from pathlib import Path
from unittest.mock import Mock,patch

import watch as w
from test_live import bmodel


class BiliRecovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.now=1_700_000_000
        for obj,key,value in ((w,'STOP',root/'stop'),(w,'OLD',root/'interrupt'),
                              (w.order,'LOCK',root/'attempt'),(w,'log',Mock()),
                              (w,'update',Mock()),(w,'popup',Mock()),
                              (w.time,'time',lambda:self.now)):
            p=patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        self.c=Mock()
        self.c.info.side_effect=lambda k:{'url':w.URL[k]}
        self.c.health.return_value=dict(connected=True,runtime='cp33-local',isolated=True)
        self.c.targets.return_value=[]
        self.r=self.worker()

    def worker(self):
        r=w.Live(self.c,{k:k for k in w.URL},False,':memory:')
        self.addCleanup(r.db.close)
        return r

    def tearDown(self):
        w.popup.assert_not_called()
        self.c.navigate.assert_not_called()
        self.c.new_tab.assert_not_called()

    def pause(self,r,response):
        with self.assertRaises(w.Pause) as caught:
            r.bstep(response)
        r.issue('b',caught.exception,paused=True)
        r.save()
        return r.state['b_pause']

    def test_retry_after_parses_seconds_and_http_dates(self):
        self.assertEqual(w.retry_after(' 240 ',self.now),240)
        self.assertEqual(w.retry_after(formatdate(self.now+431,usegmt=True),self.now),431)
        for bad in (None,'','bogus','-1','3.5',formatdate(self.now-1,usegmt=True)):
            self.assertEqual(w.retry_after(bad,self.now),0)

    def test_legacy_pause_needs_manual_refresh(self):
        prior={'epoch':self.now,'sources':{'b':{'text':'平台限制访问或要求验证，已停止该来源的自动请求'}}}
        self.r.restore_b(prior)
        self.assertEqual(self.r.state['b_pause'],dict(manual=True,stamp=self.now*1000,until=0))
        self.c.evaluate.return_value=dict(local=True,ready=True,stamp=self.now*1000)
        self.r.bstep()
        self.c.evaluate.assert_called_once_with('b',w.B_LOCAL,timeout=4)
        self.assertIn('b_pause',self.r.state)
        self.assertIsNone(w.prior_b_pause({'sources':{'b':{'text':'两天票档待复核'}}}))

    def test_verification_cannot_expire_or_be_cleared_by_stock_data(self):
        for resp in ({'http':401},{'http':403},{'http':412},{'error':'challenge'},
                     {'error':'api','code':-352},{'error':'api','code':-412}):
            with self.subTest(response=resp):
                r=self.worker()
                gate=self.pause(r,dict(resp,stamp=123))
                self.assertTrue(gate['manual'])
                self.assertIsNone(r.state['next']['b'])
                self.now+=86400
                r.bstep(bmodel())
                self.assertEqual(r.state['b_pause'],gate)
                self.c.evaluate.reset_mock()
                self.c.evaluate.return_value=dict(local=True,ready=False,stamp=124)
                r.bstep()
                self.c.evaluate.assert_called_once_with('b',w.B_LOCAL,timeout=4)
                self.assertEqual(r.state['sources']['b']['count'],0)
                self.assertEqual(r.next['b'],self.now+10)

    def test_manual_pause_survives_restart_and_checks_new_document_locally_first(self):
        gate=self.pause(self.r,dict(http=403,stamp=100,retry='200'))
        r=self.worker()
        r.restore_b(deepcopy(self.r.state))
        self.assertEqual(r.state['b_pause'],gate)
        self.now+=199
        r.bstep()
        self.c.evaluate.assert_not_called()
        self.c.info.assert_not_called()
        self.now+=1
        for probe in (dict(ready=False,stamp=101),dict(ready=True,stamp=100),
                      dict(ready=True,stamp=99),dict(ready=True),dict(ready=True,stamp='101')):
            self.c.evaluate.return_value=dict(probe,local=True)
            r.bstep()
            self.assertIn('b_pause',r.state)
            self.now=r.next['b']
        self.c.evaluate.return_value=dict(local=True,ready=True,stamp=101)
        r.bstep()
        self.assertNotIn('b_pause',r.state)
        self.assertEqual(r.state['sources']['b']['count'],0)
        for call in self.c.evaluate.call_args_list:
            self.assertEqual(call.args,('b',w.B_LOCAL))
        self.c.evaluate.return_value=bmodel()
        r.bstep()
        self.c.evaluate.assert_called_with('b',w.BJS,timeout=12)
        self.assertEqual(r.state['sources']['b']['target_s'],10)
        self.assertEqual(r.next['b'],self.now+10)

    def test_manual_pause_does_not_recreate_or_close_verification_tab(self):
        self.pause(self.r,dict(error='challenge',stamp=123))
        self.r.pool=Mock()
        self.r.background_page=Mock()
        self.r.schedule('b')
        self.r.background_page.assert_not_called()
        self.r.tabs={'b':'b'}
        self.c.evaluate.return_value=True
        self.r.cleanup()
        self.c.close_tab.assert_not_called()
        self.c.evaluate.assert_not_called()

    def test_retry_after_header_outlasts_default_backoff_across_restart(self):
        for header in ('425',formatdate(self.now+425,usegmt=True)):
            with self.subTest(header=header):
                r=self.worker()
                gate=self.pause(r,dict(http=429,retry=header,stamp=220))
                self.assertFalse(gate['manual'])
                self.assertEqual(r.state['next']['b'],self.now+425)
                resumed=self.worker()
                resumed.restore_b(deepcopy(r.state))
                self.assertEqual(resumed.next['b'],self.now+425)
                resumed.bstep()
                self.c.evaluate.assert_not_called()
                self.c.info.assert_not_called()
                self.assertIn('b_pause',resumed.state)

    def test_throttling_retries_progressively_then_recovers_slowly(self):
        for response in ({'http':429},{'error':'api','code':-509}):
            with self.subTest(response=response):
                r=self.worker()
                self.c.evaluate.reset_mock()
                self.c.evaluate.return_value=dict(response,stamp=123,retry='1')
                for i,delay in enumerate((120,240,480,960,1800,1800),1):
                    with self.assertRaises(w.Pause) as caught:r.bstep()
                    r.issue('b',caught.exception,paused=True)
                    self.assertFalse(r.state['b_pause']['manual'])
                    self.assertEqual(r.next['b'],self.now+delay)
                    self.now+=delay-1
                    r.bstep()
                    self.assertEqual(self.c.evaluate.call_count,i)
                    self.now+=1
                self.c.evaluate.return_value=bmodel()
                r.bstep()
                self.assertNotIn('b_pause',r.state)
                self.assertNotIn('b',r.fail)
                self.assertEqual(r.next['b'],self.now+10)
                self.assertEqual(r.state['sources']['b']['count'],1)
                self.now+=599
                r.bstep()
                self.assertEqual(r.state['sources']['b']['target_s'],10)
                self.now=r.next['b']
                r.bstep()
                self.assertEqual(r.b_strikes,0)
                self.assertEqual(r.state['sources']['b']['target_s'],w.daily('b'))

    def test_timed_pause_can_restore_missing_tab_only_when_due(self):
        gate=self.pause(self.r,dict(http=429,stamp=301))
        resumed=self.worker()
        resumed.restore_b(deepcopy(self.r.state))
        resumed.tabs['b']='missing-b'
        resumed.background_page=Mock()
        resumed.pool=Mock()
        self.now=gate['until']-1
        resumed.schedule('b')
        resumed.background_page.assert_not_called()
        resumed.jobs.clear()
        self.now+=1
        resumed.schedule('b')
        resumed.background_page.assert_called_once_with('b')
        resumed.issue('b','未读取到有效页面')
        self.assertGreaterEqual(resumed.next['b'],self.now+30)

    def test_recovery_respects_longer_cache_lifetime(self):
        gate=self.pause(self.r,dict(http=429,stamp=301))
        self.now=gate['until']
        self.r.bstep(dict(bmodel(),freshFor=44))
        self.assertEqual(self.r.next['b'],self.now+44)


if __name__=='__main__':unittest.main()
