import sys,tempfile,time
from pathlib import Path
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
root=Path(__file__).resolve().parent;sys.path.insert(0,str(root))
from emulator_window import Window
from replay import DEFAULT_FIRMWARE
import unittest
class HelloButton(unittest.TestCase):
 def test_stable_availability_and_click_during_tick(self):
  if not DEFAULT_FIRMWARE.exists():self.skipTest('Original firmware required')
  app=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as td:
   w=Window(state_dir=td);w.show()
   def until(test):
    end=time.monotonic()+12
    while time.monotonic()<end:
     QTest.qWait(10)
     if test():return
    raise AssertionError('UI timeout: '+w.status.text())
   until(lambda:w.ready and w.paused)
   w.auto_run=False
   # Tick pacing must not change this command's availability.
   for _ in range(8):
    assert w.hello_button.isEnabled();w.advance(20)
    assert not w.paused
    assert w.hello_button.isEnabled(),'Hello button flickers during native tick'
    until(lambda:w.paused)
   w.control_target.setCurrentIndex(1);assert not w.hello_button.isEnabled()
   w.control_target.setCurrentIndex(0);assert w.hello_button.isEnabled()
   before={p.name:p.read_bytes() for p in Path(td).iterdir() if p.suffix in ('.json','.bin')}
   w.advance(20);assert not w.paused
   w.hello_button.click();assert w.payload_demo
   until(lambda:sum(v>0 for v in w.lcd.pixels())==151 and w.paused)
   QTest.qWait(100)
   assert before=={p.name:p.read_bytes() for p in Path(td).iterdir() if p.suffix in ('.json','.bin')},'Persistent data changed'
   print('PASS: button stays enabled across ticks; busy click executes; physical target disabled; save/profile/RTC unchanged')
   w.close();QTest.qWait(100)

if __name__=="__main__":unittest.main()
