import json,sys,tempfile,subprocess,unittest,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));from bridge import GameState,environment,Firmware
class Integration(unittest.TestCase):
 def test_environment_and_sensor_saturation(self):
  self.assertEqual(environment(9,1,0)[:2],(101325,228))
  self.assertLess(environment(9,1,10000)[0],environment(9,1,0)[0])
  self.assertLess(environment(5,1,0)[1],0)
  self.assertEqual(environment(22,2,0)[1],800)
  self.assertEqual(environment(22,2,0,True)[1],850)
 def test_sky_bases_preserve_climbing_and_game_totals(self):
  for level,base in [(15,1500),(21,2500),(31,2000),(34,2500)]:
   sea=environment(9,1,0);low=environment(level,1,0);high=environment(level,1,10000)
   self.assertEqual(low[2],base);self.assertEqual(high[2]-low[2],100)
   self.assertLess(low[0],sea[0]);self.assertLess(high[0],low[0])
   self.assertAlmostEqual(low[0],101325*(1-base/44330)**5.255,delta=.5)
  g=GameState();g.update('FM1 1 1 0 9 1 0 0 0 0 0 0 0 0 0 0',10)
  g.update('FM1 1 2 0 31 1 0 0 0 0 0 10000 0 0 0 0',10.1)
  self.assertEqual(g.steps,0);self.assertEqual(g.last['height_m'],2100)
  self.assertEqual(g.last['local_height_m'],100);self.assertEqual(g.last['level_base_height_m'],2000)
 def test_steps_are_events_not_distance_or_teleports(self):
  g=GameState();line=lambda seq,count,x,paused=0:f'FM1 1 {seq} {count} 9 1 67109952 0 0 30 {x} 0 0 {paused} 0 0'
  g.update(line(1,0,0),10);g.update(line(2,0,100000),10.1);self.assertEqual(g.steps,0)
  g.update(line(3,1,100010),10.2);self.assertEqual(g.steps,1);self.assertEqual(g.last['activity'],2)
  self.assertFalse(g.update(line(2,0,0),10.3));self.assertEqual(g.steps,1)
  g.update(line(4,1,100010,1),10.4);self.assertEqual(g.last['activity'],0)
 def test_native_button_tone_finishes(self):
  import shutil,struct
  with tempfile.TemporaryDirectory() as td:
   image=Path(td)/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
   with (Path(td)/'events').open('w') as events:
    f=Firmware(image,events)
    try:
     for cmd in ['tick 200','key center down','tick 100','key center up','tick 100','key center down','tick 1400','key center up','tick 200']:f.command(cmd)
     f.audio_pcm();f.command('key right down');f.command('tick 100');f.command('key right up');f.command('tick 500');pcm=f.audio_pcm()
     samples=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
     self.assertTrue(any(samples));self.assertFalse(any(samples[-3200:]));self.assertEqual(f.audio_frequency,0)
    finally:f.close()
 def test_native_rom_steps_minute_history_and_lcd(self):
  import shutil
  with tempfile.TemporaryDirectory() as td:
   image=Path(td)/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
   with (Path(td)/'events').open('w') as events:
    f=Firmware(image,events)
    try:
     f.command('tick 200');f.command('key center down');f.command('tick 100');f.command('key center up');f.command('tick 100');f.command('key center down');f.command('tick 1400');f.command('key center up');f.command('tick 200')
     f.command('game 123 800 2 90000 400');f.command('tick 4000');self.assertTrue(any(f.lcd.pixels()));self.assertTrue(f.lcd.enabled)
     for _ in range(7):f.command('tick 10000')
     f.command('game 123 800 2 80000 -100');f.command('tick 4000')
     f.command('game 123 800 2 100000 850');f.command('tick 4000')
     f.command('checkpoint');self.assertEqual(image.stat().st_size,65536)
     self.assertFalse(f.lcd.enabled);self.assertFalse(any(f.last_pixels), 'Sleeping LCD must be blank')
    finally:f.close()
   import shutil
   (ROOT/'diagnostics').mkdir(exist_ok=True)
   shutil.copy2(image,ROOT/'diagnostics/test-meter.eeprom.bin')
   es=[json.loads(l) for l in (Path(td)/'events').read_text().splitlines()]
   steps=[e for e in es if e.get('event')=='native_step_total'];self.assertTrue(any(e['total']==123 for e in steps),steps[-3:])
   met=[e for e in es if e.get('event')=='game_native_minute_met'];self.assertTrue(met);self.assertTrue(all(100<=e['value']<=800 for e in met));energy=[e for e in es if e.get('event')=='game_native_minute_energy'];self.assertEqual([e['value'] for e in met],[e['met100'] for e in energy])
   pressure=[e for e in es if e.get('event')=='native_pressure'];self.assertTrue(any(abs(e['pascals']-90000)<5 and abs(e['temperature_tenths_c']-400)<3 for e in pressure),pressure[-3:])
   self.assertTrue(any(abs(e['pascals']-80000)<5 and abs(e['temperature_tenths_c']+100)<3 for e in pressure),pressure[-5:])
   self.assertTrue(any(abs(e['pascals']-100000)<5 and abs(e['temperature_tenths_c']-850)<3 for e in pressure),pressure[-5:])
   (ROOT/'diagnostics/native-integration.json').write_text(json.dumps({'minute_met_events':met,'latest_pressure':pressure[-3:],'step_events':steps[-3:],'lcd_enabled':True,'physical_hardware_used':False},indent=2)+'\n')
if __name__=='__main__':unittest.main()
