"""Exercise the local controller against a mock background worker only."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import main


class BiliButton(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        local=patch.object(main,'STATE',Path(tmp.name))
        local.start()
        self.addCleanup(local.stop)
        self.worker=main.Session()
        self.worker.browser=Mock()
        self.worker.tabs={'b':'owned-tab'}
        self.job=Mock()
        self.job.state={'version':main.VERSION,'pid':os.getpid(),'epoch':time.time(),'phase':'监测中'}

    def test_button_only_for_matching_background_session(self):
        state=dict(self.job.state,pid=os.getpid()+1,b_button='a'*24)
        self.assertEqual(main.bili_signal(state).parent,main.STATE)
        for changes in [dict(pid=os.getpid()),dict(pid=-1),dict(pid='../'),dict(version='old'),
                        dict(phase='已停止'),dict(epoch=time.time()-45),dict(epoch=time.time()+45),
                        dict(b_button=None),dict(b_button='.'*24),dict(b_button='b'*23)]:
            self.assertIsNone(main.bili_signal(dict(state,**changes)))
        with patch.object(main,'running',return_value=False),patch.object(main,'status',return_value=state):
            self.assertFalse(main.request_bili())
        self.assertEqual(list(main.STATE.iterdir()),[])

    def test_one_button_only_reveals_worker_owned_bili_tab(self):
        shown=threading.Event()
        self.worker.browser.show.side_effect=lambda *args:shown.set()
        def run():
            with patch.object(main,'running',return_value=True),patch.object(main,'status',return_value=self.job.state), \
                    patch.object(main.os,'getpid',return_value=self.job.state['pid']+1):
                self.worker.browser.show.assert_not_called()
                self.assertTrue(main.request_bili())
                self.assertTrue(shown.wait(3))
                self.assertFalse(main.bili_signal(self.job.state).exists())
        self.job.run.side_effect=run
        self.worker.run_background(self.job)
        self.worker.browser.show.assert_called_once_with('b',self.worker.tabs)
        self.assertEqual(list(main.STATE.iterdir()),[])

    def test_reject_old_nonempty_or_stopped_signals(self):
        def run():
            path=main.STATE/("show-b-%s-%s"%(os.getpid(),self.job.state['b_button']))
            staging=main.STATE/'staging'
            for kind in ('old','payload','stopped'):
                if kind=='old':
                    staging.touch()
                    os.utime(staging,(1,1))
                elif kind=='payload':staging.write_text('orders',encoding='utf8')
                else:
                    (main.STATE/'STOP').touch()
                    staging.touch()
                staging.rename(path)
                deadline=time.monotonic()+3
                while path.exists() and time.monotonic()<deadline:time.sleep(.02)
                self.assertFalse(path.exists())
        self.job.run.side_effect=run
        self.worker.run_background(self.job)
        self.worker.browser.show.assert_not_called()
