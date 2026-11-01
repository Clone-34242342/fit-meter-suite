import json,sys,tempfile,shutil,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bridge import Firmware,read_options
from portrait_refresh import refresh
from live_graph import preview
class RuntimeOptionsTests(unittest.TestCase):
 def test_defaults_and_persisted_options(self):
  with tempfile.TemporaryDirectory() as td:
   self.assertEqual(read_options(td),{'sleep_mode':True,'fast_updates':False,'temperature_unit':'celsius','height_unit':'metres'})
   p=Path(td)/'meter-options.txt';p.write_text('0 1\n');self.assertEqual(read_options(td),{'sleep_mode':False,'fast_updates':True,'temperature_unit':'celsius','height_unit':'metres'})
   p.write_text('1 0\n');self.assertEqual(read_options(td),{'sleep_mode':True,'fast_updates':False,'temperature_unit':'celsius','height_unit':'metres'})
   p.write_text('9 corrupted');self.assertEqual(read_options(td),{'sleep_mode':True,'fast_updates':False,'temperature_unit':'celsius','height_unit':'metres'})
 def test_sleep_blanks_then_off_wakes_and_fast_polling_is_measurably_faster(self):
  counts=[]
  for fast in (False,True):
   with self.subTest(fast=fast),tempfile.TemporaryDirectory() as td:
    folder=Path(td);image=folder/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
    with (folder/'events').open('w') as log:
     f=Firmware(image,log)
     try:
      for c in ['tick 200','key center down','tick 100','key center up','tick 100','key center down','tick 1400','key center up','tick 200']:f.command(c)
      f.configure(False,fast);f.command('game 100 100 0 101325 220');f.command('tick 2000')
      start=f.virtual_ms
      for i in range(20):
       f.command(f'game 100 100 0 {101325-i*200} {220+i}');f.command('tick 250')
      end=f.virtual_ms;self.assertAlmostEqual(end-start,5000,delta=50)
      f.command('page 11');f.command('tick 300')
      if fast:
       self.assertGreater(len(f.altitude_samples),4);self.assertNotEqual(f.display_pixels(),f.last_pixels)
      else:self.assertEqual(f.display_pixels(),f.last_pixels)
      f.configure(True,fast)
      for _ in range(7):f.command('tick 10000')
      self.assertFalse(f.lcd.enabled);self.assertFalse(any(f.display_pixels()))
      f.configure(False,fast);self.assertTrue(f.lcd.enabled);self.assertLess(f.ui_mode,17, 'Disabling sleep must wake without starting an IR connection')
     finally:f.close()
    events=[json.loads(l) for l in (folder/'events').read_text().splitlines()]
    counts.append(sum(e['event']=='native_pressure' and start<=e.get('virtual_ms',-1)<=end for e in events))
  self.assertGreater(counts[1],counts[0]*2,counts)
 def test_live_preview_does_not_mutate_native_pixels_or_draw_old_samples(self):
  pixels=bytes([1])*6144
  p=preview(pixels,[(0,0),(500,10),(1000,0)],1000)
  self.assertEqual(pixels,bytes([1])*6144);self.assertNotEqual(p,pixels)
  self.assertEqual(len(p),6144);self.assertTrue(all(0<=x<=3 for x in p))
 def test_portraits_switch_inactive_banks_and_reach_native_lcd(self):
  from custom_data import portrait
  from portrait_refresh import BANK_RECORDS
  from PIL import Image
  expected=bytearray(3200)
  for bank,record in enumerate(BANK_RECORDS):expected[record*400:(record+1)*400]=portrait(ROOT/f'assets/mario-portrait/frame-{bank}.png')
  for selector in (0,255):
   with self.subTest(selector=selector),tempfile.TemporaryDirectory() as td:
    image=Path(td)/'meter.bin';before=bytearray((ROOT/'assets/initial-meter.eeprom.bin').read_bytes())
    before[0xfc53]=selector;active=0 if selector==255 else 0x48dc;target=0x48dc if selector==255 else 0
    before[active:active+3200]=b'\xaa'*3200
    before[target:target+3200]=expected # Old equality check falsely returned unchanged here.
    image.write_bytes(before);r=refresh(image);self.assertTrue(r['changed']);after=image.read_bytes()
    self.assertEqual(after[target:target+3200],expected);self.assertEqual(after[0xfc53],255-selector)
    allowed=set(range(target,target+3200))|{0xfc53}
    self.assertTrue(all(a==b for i,(a,b) in enumerate(zip(before,after)) if i not in allowed))
    self.assertEqual(Path(r['backup']).read_bytes(),bytes(before));self.assertFalse(refresh(image)['changed'])
    with (Path(td)/'lcd.jsonl').open('w') as log:
     f=Firmware(image,log)
     try:
      f.configure(False,True);f.command('page steps');f.command('tick 100')
      pixels=f.lcd.pixels();head=bytes(pixels[y*96+x] for y in range(40) for x in range(40))
      faces=[bytes(3-round(v*3/255) for v in Image.open(ROOT/f'assets/mario-portrait/frame-{i}.png').convert('L').getdata()) for i in range(8)]
      self.assertIn(head,faces,'Native LCD still shows the Mii instead of the Mario portrait')
     finally:f.close()
if __name__=='__main__':unittest.main()
