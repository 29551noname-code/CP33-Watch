"""Run only the local Tk event handlers. No real browser or account actions."""
import tkinter as tk
import unittest
from unittest.mock import Mock,patch
from paths import ASSETS
from wizard import Guide

class GuideTest(unittest.TestCase):
    def setUp(self):
        root=self.root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        self.errors=[]
        root.report_callback_exception=lambda *args:self.errors.append(args)
        self.actions={k:Mock() for k in ('start','show','recheck','approve','console')}
        browsers=patch('background.installed',return_value={'edge':True,'chrome':True})
        browsers.start()
        self.addCleanup(browsers.stop)
        self.g=Guide(root,'auto',self.actions)
    def tearDown(self):
        self.assertEqual(self.errors,[])
    def test_no_auto_before_review(self):
        g=self.g
        g.box.current(2)
        g.first.invoke()
        self.actions['start'].assert_called_once_with('check','chrome')
        self.assertEqual(g.phase,'testing')
        g.tested('')
        g.first.invoke()
        self.actions['start'].assert_called_with('setup','chrome')
        for s,tab in [('login','orders'),('viewer','guideRoute')]:
            g.update({'setup_step':s})
            g.first.invoke()
            self.actions['show'].assert_called_with(tab)
            g.second.invoke()
        self.assertEqual(self.actions['recheck'].call_count,2)
        g.update({'setup_step':'ready','setup_rechecks':1})
        self.actions['approve'].assert_not_called()
        g.first.invoke()
        self.actions['approve'].assert_called_once()
    def test_reopening_keeps_fourth_step_and_pauses_confirmation(self):
        self.g.destroy()
        g=self.g=Guide(self.root,'chrome',self.actions)
        g.first.invoke()
        g.tested('')
        g.first.invoke()
        g.update({'setup_step':'viewer'})
        g.update({'setup_step':'ready','setup_revision':1})
        self.root.update_idletasks()
        original=(g.first['text'],g.second['text'],g.first.winfo_y(),g.first['command'])
        for i in range(10):
            g.update({'setup_step':'viewer','setup_revision':2*i+2,'automatic':'商品页读取中'})
            self.root.update_idletasks()
            self.assertIn('4 / 4',g.labels['step'].get())
            self.assertIn('商品页读取中',g.labels['note'].get())
            self.assertNotIn('已核实',g.labels['note'].get())
            self.assertEqual(str(g.first['state']),'disabled')
            g.first.invoke()
            self.assertEqual((g.first['text'],g.second['text'],g.first.winfo_y(),g.first['command']),original)
            g.update({'setup_step':'ready','setup_revision':2*i+3})
            self.assertEqual(str(g.first['state']),'normal')
        self.actions['approve'].assert_not_called()
        self.actions['show'].assert_not_called()
        g.first.invoke()
        self.actions['approve'].assert_called_once()

    def test_manual_review_waits_for_new_check_not_old_ready_status(self):
        g=self.g
        ready={'setup_step':'ready','setup_rechecks':7}
        g.update(ready)
        g.second.invoke()
        self.actions['show'].assert_called_once_with('guideRoute')
        g.update(ready)
        self.assertEqual(g.phase,'viewer')
        g.second.invoke()
        g.second.invoke()
        self.actions['recheck'].assert_called_once()
        g.update(ready)
        self.assertEqual(g.phase,'viewer')
        g.update({'setup_step':'viewer','setup_rechecks':8})
        self.assertEqual(str(g.second['state']),'normal')
        g.update({'setup_step':'ready','setup_rechecks':8})
        self.assertEqual(g.phase,'ready')
        self.actions['approve'].assert_not_called()

    def test_lock_or_login_preempts_review_even_while_waiting(self):
        g=self.g
        g.update({'setup_step':'ready'})
        g.update({'setup_step':'viewer'})
        g.update({'setup_step':'login','orders':'登录已过期'})
        self.assertEqual(g.phase,'login')
        g.update({'setup_step':'ready'})
        g.second.invoke()
        g.second.invoke()
        g.update({'setup_step':'locked','setup_pending':False,'automatic':'预选人已变化'})
        self.assertEqual(g.phase,'locked')
        self.assertIn('预选人已变化',g.labels['note'].get())
        g.first.invoke()
        self.actions['show'].assert_called_with('orders')
        self.actions['approve'].assert_not_called()

    def test_console_resume_callbacks_in_hidden_window(self):
        import main
        from types import SimpleNamespace
        with patch.object(main,'running',return_value=False),patch.object(main.Session,'launch') as launch:
            main.window(SimpleNamespace(ui_test=True,browser='auto',read_only=False,submit_unpaid=False))
            launch.assert_not_called()

    def test_old_confirmation_does_not_survive_a_round_trip(self):
        import main,os,time,tempfile
        from pathlib import Path
        ready=dict(setup_step='ready',setup_revision=5,phase='监测中',epoch=time.time(),
                   pid=os.getpid(),setup_pending=True,submit_enabled=False)
        with tempfile.TemporaryDirectory() as tmp,patch.object(main,'STATE',Path(tmp)):
            self.assertTrue(main.review_current(ready,5))
            for change in (dict(setup_revision=7),dict(setup_step='viewer'),dict(phase='已停止'),
                           dict(epoch=0),dict(pid=-1),dict(submit_enabled=True),dict(setup_pending=False)):
                self.assertFalse(main.review_current(dict(ready,**change),5))
            (main.STATE/'order-attempt.lock').touch()
            self.assertFalse(main.review_current(ready,5))

    def test_help_opens_the_readme_only_on_request(self):
        with patch('wizard.webbrowser.open') as browser:
            self.g.update({'setup_step':'viewer','automatic':'预选页还没完整显示'})
            browser.assert_not_called()
            self.g.help.invoke()
            browser.assert_called_once_with('https://github.com/29551noname-code/CP33-Watch#help')
            self.actions['approve'].assert_not_called()

    def test_errors_give_a_step_and_do_not_repeat_private_messages(self):
        import main
        for exc,expected in ((PermissionError('sample-private-value'),'下载文件夹'),
                             (FileNotFoundError('sample-private-value'),'全部解压'),
                             (TimeoutError('sample-private-value'),'网络'),
                             (RuntimeError('Notification window failed'),'提醒窗口')):
            exc.cp33_test_step='模拟 12 月 26 日购票'
            text=main.describe(exc)
            self.assertIn(expected,text)
            self.assertIn('模拟 12 月 26 日购票',text)
            self.assertNotIn('sample-private-value',text)

    def test_read_only(self):
        self.g.second.invoke()
        self.actions['start'].assert_called_once_with('read','auto')
        self.actions['approve'].assert_not_called()
    def test_failure_returns_to_browser_choice(self):
        self.g.first.invoke()
        self.g.tested('模拟失败')
        self.assertEqual(self.g.phase,'start')
        self.assertIn('模拟失败',self.g.labels['note'].get())
        self.actions['approve'].assert_not_called()
    def test_existing_order_only_opens_its_page(self):
        self.g.update({'setup_step':'ready'})
        self.g.update({'setup_step':'locked'})
        self.g.first.invoke()
        self.actions['show'].assert_called_once_with('orders')
        self.actions['approve'].assert_not_called()
    def test_browser_not_installed(self):
        with patch('background.installed',return_value={}):
            self.g.start()
            self.assertEqual(self.g.phase,'install')
        self.g.alt.invoke()
        self.assertEqual(self.g.phase,'start')
        self.actions['start'].assert_not_called()
