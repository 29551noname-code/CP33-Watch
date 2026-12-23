"""Operating-system helpers. No browser, network or real notifications."""
import tempfile,unittest
import tkinter as tk
from pathlib import Path
from unittest.mock import Mock,patch
import desktop,main,background

class Desktop(unittest.TestCase):
    def test_second_open_in_same_process_sees_lock(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(main,'STATE',Path(tmp)):
            self.assertFalse(main.running())
            with main.single():
                self.assertTrue(main.running())
                with self.assertRaises(main.AlreadyRunning):
                    with main.single():pass
            self.assertFalse(main.running())
    def test_awake_begins_and_ends(self):
        with desktop.Awake() as hold:
            self.assertEqual(bool(hold.token),desktop.MAC)
        self.assertFalse(hold.token)
    def test_button_respects_state(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        first,second=Mock(),Mock()
        b=desktop.button(root,text='a',command=first,bg='#124b42',fg='white')
        b.invoke()
        b.configure(command=second)
        b.invoke()
        b.configure(state='disabled')
        b.invoke()
        first.assert_called_once()
        second.assert_called_once()
    @unittest.skipUnless(desktop.MAC,'macOS browser lifetime')
    def test_closed_windows_count_as_disconnected(self):
        c=object.__new__(background.Browser)
        c.pipe=Mock()
        c.home=None
        c.pipe.call.return_value={'targetInfos':[]}
        self.assertEqual(c.targets(),[])
        c.pipe.close.assert_not_called()
        c.home='home'
        c.pipe.call.return_value=None
        c.targets()
        c.pipe.close.assert_not_called()
        c.pipe.call.return_value={'targetInfos':[]}
        c.targets()
        c.pipe.close.assert_called_once()

if __name__=='__main__':unittest.main()
