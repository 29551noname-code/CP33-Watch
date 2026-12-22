"""No audible output on the test machine."""
import io
import unittest
import wave
from array import array
from unittest.mock import patch
import chime

class BellTests(unittest.TestCase):
    def test_one_and_two_notes(self):
        for paid in (False,True):
            with self.subTest(paid=paid),wave.open(io.BytesIO(chime.bell(paid))) as f:
                self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate()),(1,2,24000))
                pcm=array('h',f.readframes(f.getnframes()))
                self.assertLess(max(map(abs,pcm)),32767)
                self.assertGreater(max(pcm[:2000]),10000)
                self.assertLess(max(map(abs,pcm[-1200:])),240)
                self.assertEqual(max(pcm[8700:10200])>10000,paid)
    def test_self_test_is_silent(self):
        with patch.object(chime,'Thread') as thread,patch.object(chime.winsound,'PlaySound') as play:
            chime.notify(payment=True,test=True)
            chime.notify(payment=False,test=True)
            thread.assert_not_called()
            play.assert_not_called()
    def test_fallback(self):
        with patch.object(chime.winsound,'PlaySound',side_effect=RuntimeError),patch.object(chime.winsound,'MessageBeep') as fallback:
            chime.sound()
            fallback.assert_called_once()
    def test_chime_runs_off_ui_thread(self):
        with patch.object(chime,'Thread') as thread:
            chime.notify(payment=True)
            self.assertTrue(thread.call_args.kwargs['daemon'])
            self.assertEqual(thread.call_args.kwargs['args'],(True,))
            thread.return_value.start.assert_called_once()
