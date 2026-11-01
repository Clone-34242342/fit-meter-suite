"""Compare normal native sleep with Mario's explicit always-on display policy."""
import sys,unittest,tempfile,shutil,subprocess,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bridge import Firmware
from replay import DEFAULT_FIRMWARE

class AwakeTests(unittest.TestCase):
 def test_always_awake_preserves_original_connection_timeout(self):
  commands='tick 100\nkey center down\ntick 3400\nkey center up\n'+'tick 10000\n'*4+'quit\n'
  p=subprocess.run([str(ROOT.parent/'fitmeter-rl78-lab/fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--keep-display-awake','--eeprom-in',str(ROOT/'assets/initial-meter.eeprom.bin'),'--max-steps','30000000'],input=commands,text=True,capture_output=True,check=True,timeout=20)
  es=[json.loads(l) for l in p.stdout.splitlines()]
  modes=[e for e in es if e['event']=='normal_ui_mode']
  connecting=next(e for e in modes if e['value']==19)
  failure=next(e for e in modes if e['value']==20)
  normal=next(e for e in modes if e['value']<17 and e['virtual_ms']>failure['virtual_ms'])
  self.assertLess(normal['virtual_ms']-connecting['virtual_ms'],15000)
  self.assertEqual(next(e['value'] for e in es if e['event']=='session_return'),0xe1)
  self.assertEqual(es[-1]['stop'],'debugger_closed')
 def test_mario_lcd_stays_live_after_normal_idle_sleep_deadline(self):
  for enabled in (False,True):
   with self.subTest(keep_awake=enabled),tempfile.TemporaryDirectory() as td:
    image=Path(td)/'meter';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
    with (Path(td)/'events').open('w') as events:
     f=Firmware(image,events,keep_awake=enabled)
     try:
      for c in ['tick 200','key center down','tick 100','key center up','tick 100','key center down','tick 1400','key center up','tick 200','page steps','tick 100']:f.command(c)
      f.command('game 100 350 1 101325 220')
      for _ in range(13):f.command('tick 10000')
      if enabled:
       self.assertTrue(f.lcd.enabled);self.assertNotIn(f.ui_mode,(17,18))
       frames=set()
       f.command('game 200 800 2 101325 220')
       for _ in range(50):f.command('tick 100');frames.add(bytes(f.last_pixels))
       self.assertGreater(len(frames),1,'Native LCD and portrait stopped advancing')
       self.assertTrue(f.lcd.enabled)
      else:
       self.assertFalse(f.lcd.enabled);self.assertIn(f.ui_mode,(17,18));self.assertFalse(any(f.last_pixels))
     finally:f.close()
if __name__=='__main__':unittest.main()
