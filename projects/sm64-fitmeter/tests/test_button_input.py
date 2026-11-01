import json,shutil,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from button_input import ButtonInput
from bridge import Firmware,ROOT
from replay import DEFAULT_FIRMWARE
class ButtonEdges(unittest.TestCase):
 def test_short_taps_keep_both_edges_and_release_interval(self):
  b=ButtonInput();b.push(1);self.assertEqual(b.poll(0),1)
  b.push(0);b.push(1);b.push(0)
  self.assertEqual([b.poll(t) for t in (17,46,47,93,94,140,141)], [1,1,0,0,1,1,0])
 def test_overloaded_input_never_builds_a_long_backlog(self):
  b=ButtonInput();b.push(1);b.poll(0)
  for i in range(100):b.push(i%2)
  b.push(0);self.assertLessEqual(len(b.transitions),4);self.assertGreater(b.coalesced,0)
  for t in range(47,283,47):b.poll(t)
  self.assertEqual(b.applied,0);self.assertFalse(b.transitions)
 def test_holds_are_not_repeated_and_loss_of_focus_releases(self):
  b=ButtonInput();b.push(2)
  self.assertEqual(b.poll(0),2);self.assertEqual(b.poll(4000),2);self.assertFalse(b.transitions)
  self.assertEqual(b.poll(4001,active=False),0);self.assertFalse(b.transitions)
  b.push(2);self.assertEqual(b.poll(4002),2)
@unittest.skipUnless(DEFAULT_FIRMWARE.exists(),'Original firmware required')
class NativeButtons(unittest.TestCase):
 def run_tap(self,latched):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);image=p/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
   with (p/'events').open('w') as log:
    f=Firmware(image,log)
    try:
     f.configure(False,False)
     if latched:f.command('input digital on')
     f.command('page steps');f.command('tick 300');initial=f.ui_mode
     b=ButtonInput();pressed=0
     for i in range(40):
      desired=2 if i<2 else 0 # One 34-ms tap from a 30-Hz game.
      b.push(desired);new=b.poll(f.virtual_ms) if latched else desired
      if new!=pressed:f.command('key center '+('down' if new else 'up'));pressed=new
      f.command('tick 17')
     final=f.ui_mode
    finally:f.close()
   return initial,final
 def test_one_frame_tap_reaches_original_debouncer(self):
  initial,raw=self.run_tap(False);start,latched=self.run_tap(True)
  self.assertEqual(initial,start);self.assertEqual(raw,initial,'Baseline should reproduce the missed short press')
  self.assertNotEqual(latched,start,'Latched tap must reach the native menu dispatcher')
 def test_twelve_rapid_presses_are_twelve_native_menu_changes(self):
  for bit,key in [(1,'left'),(4,'right'),(2,'center')]:
   with self.subTest(key=key),tempfile.TemporaryDirectory() as td:
    p=Path(td);image=p/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
    with (p/'events').open('w') as log:
     f=Firmware(image,log)
     try:
      f.configure(False,False);f.command('input digital on');f.command('page steps');f.command('tick 300')
      b=ButtonInput();pressed=0;modes=[f.ui_mode]
      for i in range(150):
       b.push(bit if i<72 and i%6<3 else 0);new=b.poll(f.virtual_ms)
       if new!=pressed:f.command(f'key {key} '+('down' if new else 'up'));pressed=new
       f.command('tick 17')
       if f.ui_mode!=modes[-1]:modes.append(f.ui_mode)
      self.assertEqual(len(modes)-1,12,modes);self.assertFalse(b.transitions)
     finally:f.close()
 def test_center_hold_keeps_the_native_connect_timer(self):
  entries=[]
  for digital in (False,True):
   with self.subTest(digital=digital),tempfile.TemporaryDirectory() as td:
    p=Path(td);image=p/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
    with (p/'events').open('w') as log:
     f=Firmware(image,log)
     try:
      f.configure(False,False);f.command('page steps');f.command('tick 300')
      if digital:f.command('input digital on')
      start=f.virtual_ms;f.command('key center down')
      for _ in range(18):f.command('tick 100')
      f.command('key center up');f.command('tick 100')
     finally:f.close()
    events=[json.loads(l) for l in (p/'events').read_text().splitlines()]
    times=[e['virtual_ms']-start for e in events if e['event']=='normal_ui_mode' and e['value']==19]
    self.assertTrue(times);entries.append(times[0])
  self.assertLess(abs(entries[0]-entries[1]),100)
if __name__=='__main__':unittest.main()
