"""Native minute classifications and persisted Wii U activity/MET/step streams."""
import json,shutil,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bridge import Firmware,GameState,LAB
from replay import DEFAULT_FIRMWARE
class TelemetryActivity(unittest.TestCase):
 def test_slow_tiptoe_stays_light_between_real_footfalls(self):
  g=GameState();now=time.monotonic();line=lambda seq,count:f'FM1 1 {seq} {count} 9 1 67109952 0 146 2 0 0 0 0 0 0'
  g.update(line(1,0),now);g.update(line(2,1),now+.1);g.update(line(3,1),now+1.5)
  self.assertEqual(g.steps,1);self.assertEqual(g.last['activity_kind'],'light');self.assertEqual(g.last['estimated_met100'],180)
 def test_airborne_and_swimming_do_not_continue_recent_walking(self):
  g=GameState();now=time.monotonic()
  for seq,count,action in [(1,0,1024),(2,1,1024),(3,1,2048),(4,1,8192),(5,1,1<<28)]:
   g.update(f'FM1 1 {seq} {count} 9 1 {action} 0 72 30 0 0 0 0 0 0',now+seq*.1)
   if seq>=3:self.assertEqual(g.last['activity_kind'],'resting')
  self.assertEqual(g.steps,1)
@unittest.skipUnless(DEFAULT_FIRMWARE.exists(),'Original Fit Meter firmware required')
class ActivitySave(unittest.TestCase):
 def test_calories_use_game_effort_instead_of_synthetic_gait_or_rolling_met(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);image=p/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
   with (p/'events.jsonl').open('w') as events:
    f=Firmware(image,events)
    try:
     f.configure(False,True)
     # Deliberately contradictory gait and old rolling mean: instantaneous rest
     # must not burn active calories merely because the fake sensor is walking.
     f.command('game 100 800 1 101325 220 100')
     for _ in range(13):f.command('tick 10000')
     # Then change only instantaneous effort. Calorie arithmetic must respond,
     # and the native full-minute MET record must use that same effort interval.
     f.command('game 100 100 1 101325 220 800')
     for _ in range(13):f.command('tick 10000')
    finally:f.close()
   ev=[json.loads(l) for l in (p/'events.jsonl').read_text().splitlines()]
   en=[e for e in ev if e.get('event')=='game_native_minute_energy']
   cal=[e for e in ev if e.get('event')=='game_native_calories']
   self.assertGreaterEqual(len(en),4)
   self.assertTrue(all(e['native_q10_sum']==0 for e in en[:2]),en)
   self.assertTrue(all(e['calories']==0 for e in cal[:2]),cal)
   self.assertEqual(en[-1]['met100'],800)
   self.assertGreater(cal[-1]['calories'],cal[-2]['calories'])
   print('Native calorie response:',[e['calories'] for e in cal],flush=True)
 def test_native_categories_are_saved_and_read_by_original_protocol(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);image=p/'meter.bin'
   # Full tag history is a native registered-meter feature. Pair a generic
   # fixture through original command 80; never force a private identity or flag.
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','pairing','--eeprom-in',str(ROOT/'assets/initial-meter.eeprom.bin'),'--eeprom-out',str(image),'--output',str(p/'pair')],check=True,capture_output=True,timeout=20)
   class Clock(datetime):
    @classmethod
    def now(cls,tz=None):return cls(2026,10,31,4,0,0,tzinfo=tz)
   with patch('bridge.datetime',Clock),(p/'events.jsonl').open('w') as events:
    f=Firmware(image,events);total=100
    try:
     f.configure(False,True)
     for met,activity,pressure,increment in [(100,0,101325,0),(180,1,101325,5),(350,1,101325,20),(800,2,101325,30),(350,1,100100,20),(350,1,101325,20),(100,0,101325,0)]:
      for _ in range(14):
       total+=increment;f.command(f'game {total} {met} {activity} {pressure} 220');f.command('tick 10000')
     f.command('checkpoint')
    finally:f.close()
   ev=[json.loads(l) for l in (p/'events.jsonl').read_text().splitlines()]
   tags=[e['activity_tag'] for e in ev if e.get('event')=='game_native_minute_altitude']
   self.assertTrue({0,2,5,7,15,25}.issubset(tags),tags)
   results={}
   for mode in ['tags','activity','steps','calories']:
    out=p/mode;subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode',mode,'--eeprom-in',str(image),'--output',str(out)],check=True,capture_output=True,timeout=20)
    report=json.loads((out/'report.json').read_text());self.assertTrue(report['passed']);results[mode]=bytes.fromhex(report['operations'][0]['hex'])
   def unpack(data):
    encoded=data.split(b'\xfc',1)[0][:-6];values=[];i=0
    while i<len(encoded):
     v=encoded[i];i+=1
     if v>=252:break # Native padding / date and segment delimiters are not samples.
     if i<len(encoded) and encoded[i]==0:values.extend([0]*v);i+=1
     else:values.append(v)
    return values
   saved_tags=unpack(results['tags']);saved_met=unpack(results['activity'])
   self.assertEqual(saved_tags,list(reversed(tags)),results['tags'][:48].hex())
   self.assertTrue({0,8,25,70}.issubset(saved_met),saved_met) # (MET - 1) in tenths
   self.assertEqual(int.from_bytes(results['steps'][:2],'big'),total)
   saved_calories=int.from_bytes(results['calories'][:2],'big')
   energies=[e for e in ev if e.get('event')=='game_native_minute_energy']
   calorie_events=[e for e in ev if e.get('event')=='game_native_calories']
   self.assertTrue(energies);self.assertEqual(len(energies),len(calorie_events))
   self.assertEqual(calorie_events[0]['calories'],0) # Rest adds no active calories.
   self.assertTrue(any(e['met100']==800 for e in energies),energies)
   self.assertEqual(saved_calories,calorie_events[-1]['calories'])
   # Cold boot only the saved EEPROM, without telemetry, restores that same total.
   with patch('bridge.datetime',Clock),(p/'cold.jsonl').open('w') as cold:
    fresh=Firmware(image,cold)
    try:
     fresh.command('tick 500');restored=fresh.restored_state
     fresh.configure(False,True);fresh.command(f'game {total} 100 0 101325 220 100')
     for _ in range(7):fresh.command('tick 10000')
    finally:fresh.close()
   self.assertIsNotNone(restored);self.assertEqual(restored['calories'],saved_calories)
   self.assertEqual(restored['steps'],total)
   cold_events=[json.loads(l) for l in (p/'cold.jsonl').read_text().splitlines()]
   resumed=[e['calories'] for e in cold_events if e.get('event')=='game_native_calories']
   self.assertTrue(resumed);self.assertTrue(all(v==saved_calories for v in resumed),resumed)
   from activity_graph import graph_category
   self.assertTrue({'resting','light_activity','walking','running','ascending','descending'}.issubset({graph_category(t) for t in saved_tags}))
   # Same physiological estimate drives both native calorie inputs and saved METs.
   # Original ROM rounds MET history to tenths; tolerate that quantization.
   written=[e['value'] for e in ev if e.get('event')=='game_native_minute_met']
   self.assertEqual(len(written),len(energies))
   self.assertEqual(written,[e['met100'] for e in energies])
   self.assertGreater(saved_calories,0)
   print('Persisted tags:',saved_tags,'MET codes:',saved_met,'steps:',total,flush=True)
if __name__=='__main__':unittest.main()
