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
        g.update({'setup_step':'ready'})
        self.actions['approve'].assert_not_called()
        g.first.invoke()
        self.actions['approve'].assert_called_once()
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
