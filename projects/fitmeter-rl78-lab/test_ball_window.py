# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile,unittest,time,json
from pathlib import Path
from datetime import datetime
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from ball_window import BallWindow
from ball_audio import beep_pcm,PCMStream
from rtc_runtime import save_clock
class BallWindowTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def test_boot_menu_counts_restart_gameover_sleep_clock_and_visible_controls(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);rtc=p/'meter.rtc.json';save_clock(rtc,datetime(2026,11,1,12,34,56));before=rtc.read_bytes()
   w=BallWindow(p/'ball',clock_path=rtc);w.resize(500,450);w.show();QTest.qWait(20);w.timer.stop()
   self.assertTrue(w.waiting);self.assertTrue(w.clock_text().startswith('12:34:'))
   self.assertTrue(w.rect().contains(w.new_button.geometry()))
   size=w.size()
   for _ in range(10):w.draw();QTest.qWait(1)
   self.assertEqual(w.size(),size,'LCD pixmap must not expand the layout')
   QTest.keyClick(w,Qt.Key_Left);self.assertEqual(w.mode.currentIndex(),1);self.assertTrue(w.waiting)
   QTest.keyClick(w,Qt.Key_Down);self.assertFalse(w.waiting);self.assertEqual(w.game.count,2)
   QTest.keyClick(w,Qt.Key_1);self.assertEqual(w.game.count,1)
   QTest.keyClick(w,Qt.Key_3);self.assertEqual(w.game.count,3)
   QTest.keyClick(w,Qt.Key_X);self.assertFalse(any(w.game.pixels(clock=w.clock_text())))
   QTest.keyClick(w,Qt.Key_X);self.assertTrue(w.game.awake)
   w.game.over=True;w.menu_elapsed_ms=0;w.advance_time(9999);self.assertTrue(w.game.awake)
   w.advance_time(1);self.assertFalse(w.game.awake);self.assertFalse(any(w.game.pixels(clock=w.clock_text())))
   QTest.keyClick(w,Qt.Key_Left);self.assertEqual(w.mode.currentIndex(),1);self.assertTrue(w.game.over);self.assertTrue(w.game.awake)
   QTest.keyClick(w,Qt.Key_X);self.assertFalse(w.game.over);self.assertEqual(w.game.count,2)
   w.game.score=123;w.new_button.click();self.assertEqual(w.game.score,0)
   self.assertEqual(rtc.read_bytes(),before,'Ball must only read the shared meter clock')
   w.close();w.audio.close();QTest.qWait(10)
 def test_beep_samples_are_finite_distinct_and_queue_silences_afterward(self):
  notes=[beep_pcm(i)for i in range(3)];self.assertTrue(all(len(n)==1608 for n in notes));self.assertEqual(len(set(notes)),3)
  q=PCMStream();q.enqueue(notes[0]);out=q.readData(2000);self.assertTrue(any(out[:1608]));self.assertFalse(any(out[1608:]));self.assertEqual(q.pending,0)
  q.enqueue(notes[1]);q.clear();self.assertFalse(any(q.readData(2000)))
if __name__=='__main__':unittest.main()
