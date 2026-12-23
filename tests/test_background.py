"""Local-only tests for background operation and per-source scheduling."""
import unittest
import json
import threading
import tempfile
from pathlib import Path
from unittest.mock import Mock,patch
from concurrent.futures import Future,ThreadPoolExecutor
import watch as w
from background import Browser,TrialDirectory,open_missing,deadline
from rules import URL,period
from test_live import bmodel

class Background(unittest.TestCase):
    def test_trial_cleanup_retries_sharing_violation(self):
        busy=PermissionError('profile database in use')
        busy.winerror=32
        trial=TrialDirectory()
        self.addCleanup(trial.cleanup)
        with patch.object(tempfile.TemporaryDirectory,'cleanup',side_effect=[busy,None]) as clean,patch('background.time.sleep') as wait:
            trial.cleanup()
            self.assertEqual(clean.call_count,2)
            wait.assert_called_once_with(.1)
    def test_trial_retry_scoped_to_own_profile(self):
        trial=TrialDirectory()
        self.addCleanup(trial.cleanup)
        error=PermissionError('file busy')
        error.winerror=5
        error.filename=str(Path(trial.name)/'profile-edge'/'Default'/'sample')
        with patch.object(tempfile.TemporaryDirectory,'cleanup',side_effect=[error,None]) as clean,patch('background.time.sleep'):
            trial.cleanup()
            self.assertEqual(clean.call_count,2)
        error.filename=str(Path(trial.name)/'unrelated'/'sample')
        with patch.object(tempfile.TemporaryDirectory,'cleanup',side_effect=error),patch('background.time.sleep') as wait:
            with self.assertRaises(PermissionError):trial.cleanup()
            wait.assert_not_called()
    def test_normal_profile_is_never_closed_or_waited_for(self):
        c=Browser.__new__(Browser)
        c.trial=None
        c.process=Mock()
        c.pipe=Mock()
        c.dispose()
        c.pipe.close.assert_called_once()
        c.pipe.call.assert_not_called()
        c.process.wait.assert_not_called()
    def test_slow_trial_process_is_not_reported_as_success(self):
        import subprocess
        from background import BrowserError
        c=Browser.__new__(Browser)
        c.trial='synthetic'
        c.process=Mock()
        c.process.wait.side_effect=subprocess.TimeoutExpired('test',18)
        c.pipe=Mock()
        with self.assertRaises(BrowserError):c.dispose()
        c.pipe.close.assert_called_once()
        c.process.wait.assert_called_once_with(timeout=18)
    def test_trial_cleanup_reports_permanent_errors(self):
        error=OSError('access denied')
        error.winerror=5
        trial=TrialDirectory()
        self.addCleanup(trial.cleanup)
        with patch.object(tempfile.TemporaryDirectory,'cleanup',side_effect=error) as clean,patch('background.time.sleep') as wait:
            with self.assertRaises(OSError):trial.cleanup()
            clean.assert_called_once()
            wait.assert_not_called()
    def test_trial_cleanup_has_a_deadline(self):
        busy=PermissionError('profile database remains locked')
        busy.winerror=32
        trial=TrialDirectory()
        self.addCleanup(trial.cleanup)
        with patch.object(tempfile.TemporaryDirectory,'cleanup',side_effect=busy) as clean,patch('background.time.sleep'):
            with self.assertRaises(PermissionError):trial.cleanup()
            self.assertEqual(clean.call_count,6)
    def test_guide_login_parameters_are_not_replayed(self):
        c=Mock()
        c.info.return_value={'url':URL['guideRoute']+'&from=login'}
        c.evaluate.side_effect=[101,205,'a'*64]
        order=w.order.Order(c,Mock(),Mock(),days=(26,27))
        self.assertEqual(order.refresh('viewer','reference'),'a'*64)
        c.navigate.assert_called_once_with('viewer',URL['guideRoute'])
    def test_reject_unrelated_guide(self):
        c=Mock()
        order=w.order.Order(c,Mock(),Mock(),days=(26,27))
        for url in (URL['guideRoute'].replace('1096','1000'),URL['guideRoute']+'&act_id=',
                    URL['guideRoute'].replace('279514','0'),URL['guideRoute']+'&goods_id=279514'):
            c.info.return_value={'url':url}
            with self.assertRaises(w.order.StopOrder):order.refresh('viewer','reference')
        c.navigate.assert_not_called()
        c.evaluate.assert_not_called()
    def test_cpp_redirect_has_separate_login_state(self):
        c=Mock()
        c.info.return_value={'url':'https://cp.allcpp.cn/'}
        c.evaluate.return_value=True
        job=w.Live(c,{k:k for k in URL},False,':memory:')
        try:
            with patch.object(job,'check'),self.assertRaisesRegex(w.Pause,'CPP 票页需登录'):
                job.ensure('cpp')
        finally:job.db.close()
    def test_all_hours(self):
        for hour in range(24):
            self.assertEqual([period(k,hour) for k in ('xm','b','feed','qgm','cpp','trip','orders')],[1,.89,30,60,60,60,1800])
            self.assertEqual(period('xm',hour,True),1)
    def test_bili_target_and_minimum_rest(self):
        self.assertAlmostEqual(deadline(100,period('b'),100.19),100.89)
        self.assertGreaterEqual(deadline(100,period('b'),102),102.5)
    def test_one_second_schedule(self):
        self.assertEqual(deadline(100,1,100.25),101)
        self.assertGreater(deadline(100,1,103),103)
    def test_no_backlog(self):
        self.assertEqual(deadline(100,5,101),105)
        self.assertGreater(deadline(100,5,120),120)
    def test_locked_out_of_foreground(self):
        c=object.__new__(Browser)
        with self.assertRaises(ValueError):c.new_tab(URL['b'],background=False)
        c.evaluate=Mock(return_value=False)
        c._get_ok=Mock()
        self.assertFalse(c.navigate('a',URL['xm']))
        c._get_ok.assert_not_called()
    def mock_browser(self):
        c=Browser.__new__(Browser)
        c.trial=None
        c.restore_lock=threading.RLock()
        c.home='home'
        c.tabs=set()
        c.pipe=Mock()
        c.targets=Mock(return_value=[{'targetId':'home'}])
        return c
    def test_manual_open_binds_only_new_official_tabs(self):
        for key in ('guideRoute','orders'):
            with self.subTest(key=key),patch('background.write') as write:
                c=self.mock_browser()
                tabs={key:'missing-'+key,'xm':'product'}
                # A user's unrelated tab with the right URL is not our target.
                c.targets.return_value.append({'targetId':'unowned','url':URL[key]})
                c.pipe.call.return_value={'targetId':'manual'}
                c.show(key,tabs)
                c.pipe.call.assert_called_once_with('Target.createTarget',{'url':URL[key],'background':False},timeout=12)
                self.assertEqual(tabs,{key:'manual','xm':'product'})
                self.assertIn('manual',c.tabs)
                write.assert_called_once_with('tabs.json',json.dumps(tabs,indent=2))
                c.pipe.call.return_value={'targetInfo':{'url':URL[key]}}
                c.show(key,tabs)
                c.pipe.call.assert_called_with('Target.activateTarget',{'targetId':'manual'})
                self.assertEqual(write.call_count,1)
    @patch('background.write')
    def test_uncertain_or_failed_manual_open_preserves_binding(self,write):
        c=self.mock_browser()
        tabs={'guideRoute':'original'}
        c.tabs.add('original')
        c.pipe.call.return_value=None
        for rows in ([],[{'targetId':'original'}],[{}]):
            c.targets.return_value=rows
            c.show('guideRoute',tabs)
            c.pipe.call.assert_called_once_with('Target.getTargetInfo',{'targetId':'original'})
            c.pipe.call.reset_mock()
        c.targets.return_value=[{'targetId':'home'}]
        c.show('guideRoute',tabs)
        c.pipe.call.assert_called_with('Target.createTarget',{'url':URL['guideRoute'],'background':False},timeout=12)
        self.assertEqual(tabs,{'guideRoute':'original'})
        write.assert_not_called()
    @patch('background.write')
    def test_manual_open_preserves_login_cashier_and_other_pages(self,write):
        c=self.mock_browser()
        c.tabs.add('bound')
        for key in ('guideRoute','orders'):
            tabs={key:'bound'}
            for route in ('login','cashier','good-detail/other'):
                c.pipe.call.reset_mock()
                c.pipe.call.return_value={'targetInfo':{'url':'https://m.ecom.mgtv.com/'+route}}
                c.show(key,tabs)
                self.assertEqual([x.args[0] for x in c.pipe.call.call_args_list],
                                 ['Target.getTargetInfo','Target.activateTarget'])
            c.pipe.call.reset_mock()
            c.pipe.call.return_value={'targetInfo':{'url':'https://example.org/'}}
            c.show(key,tabs)
            c.pipe.call.assert_called_once_with('Target.getTargetInfo',{'targetId':'bound'})
            self.assertEqual(tabs,{key:'bound'})
        write.assert_not_called()
    @patch('background.write')
    def test_manual_and_background_restore_share_one_binding(self,write):
        c=self.mock_browser()
        tabs={'guideRoute':'missing-guideRoute'}
        creating,waiting,released=(threading.Event() for _ in range(3))
        def create(url,background):
            creating.set()
            self.assertTrue(released.wait(3))
            c.targets.return_value.append({'targetId':'manual'})
            return 'manual'
        c._create=Mock(side_effect=create)
        def restore():
            waiting.set()
            return open_missing(c,tabs,'guideRoute',Mock())
        with ThreadPoolExecutor(max_workers=2) as pool:
            clicked=pool.submit(c.show,'guideRoute',tabs)
            try:
                self.assertTrue(creating.wait(3))
                worker=pool.submit(restore)
                self.assertTrue(waiting.wait(3))
            finally:released.set()
            clicked.result(timeout=3)
            self.assertFalse(worker.result(timeout=3))
        c._create.assert_called_once_with(URL['guideRoute'],False)
        self.assertEqual(tabs,{'guideRoute':'manual'})
        write.assert_called_once_with('tabs.json',json.dumps(tabs,indent=2))
    def test_missing_tab_only(self):
        c=Mock()
        c.targets.return_value=[]
        tabs={'b':'old'}
        save=Mock()
        self.assertFalse(open_missing(c,tabs,'b',Mock(),save))
        c.targets.return_value=[{'targetId':'old'}]
        self.assertFalse(open_missing(c,tabs,'b',Mock(),save))
        c.new_tab.assert_not_called()
        c.targets.return_value=[{'targetId':'different'}]
        c.new_tab.return_value='bg'
        self.assertTrue(open_missing(c,tabs,'b',Mock(),save))
        c.new_tab.assert_called_once_with(URL['b'],background=True)
        self.assertEqual(tabs['b'],'bg')
        save.assert_called_once()
    def test_stop_prevents_tab_restore(self):
        c=Mock()
        check=Mock(side_effect=w.Done)
        with self.assertRaises(w.Done):open_missing(c,{'b':'old'},'b',check)
        c.new_tab.assert_not_called()
    def test_slow_source_does_not_block_bili_or_spawn_duplicate(self):
        c=Mock()
        tabs={k:k for k in URL}
        with tempfile.TemporaryDirectory() as tmp, patch.object(w,'log'),patch.object(w,'update'),patch.object(w,'popup'):
            job=w.Live(c,tabs,False,Path(tmp)/'fake.sqlite')
            job.pool=Mock()
            xm,b=Future(),Future()
            job.pool.submit.side_effect=[xm,b]
            try:
                self.assertFalse(job.schedule('xm'))
                self.assertFalse(job.schedule('b'))
                self.assertFalse(job.schedule('xm'))
                self.assertEqual(job.pool.submit.call_count,2)
                b.set_result(bmodel())
                self.assertTrue(job.schedule('b'))
                self.assertEqual(job.state['sources']['b']['count'],1)
                self.assertEqual(list(job.jobs),['xm'])
                self.assertFalse(job.schedule('xm'))
            finally:job.db.close()
    def test_no_unsafe_rebinding_after_checkout(self):
        c=Mock()
        c.info.return_value=None
        job=w.Live(c,{k:k for k in URL},True,':memory:')
        try:
            job.held=True
            with self.assertRaises(w.BadRead):job.background_page('xm')
            c.new_tab.assert_not_called()
        finally:job.db.close()
if __name__=='__main__':unittest.main()
