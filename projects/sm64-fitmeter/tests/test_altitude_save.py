"""Read saved altitude via the original firmware, independently of HUD previews."""
import json,os,shutil,subprocess,sys,tempfile,unittest
from datetime import datetime
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bridge import Firmware,LAB
from replay import DEFAULT_FIRMWARE
@unittest.skipUnless(DEFAULT_FIRMWARE.exists(),'Original Fit Meter firmware required')
class AltitudeSave(unittest.TestCase):
 def test_fast_polling_keeps_native_altitude_history_across_restart(self):
  for second in (0,23):
   with self.subTest(second=second):
    class Clock(datetime):
     @classmethod
     def now(cls,tz=None):return cls(2026,10,31,4,0,second,tzinfo=tz)
    with patch('bridge.datetime',Clock):self.verify_save(100100 if second==0 else 80000)
 def verify_save(self,low_pressure):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);image=p/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
   with (p/'events.jsonl').open('w') as events:
    f=Firmware(image,events)
    try:
     f.configure(False,True)
     for pressure in (101325,low_pressure,101325,101325):
      f.command(f'game 123 350 1 {pressure} 220')
      for _ in range(7):f.command('tick 10000')
     f.command('checkpoint')
    finally:f.close()
   ev=[json.loads(l) for l in (p/'events.jsonl').read_text().splitlines()]
   samples=[e['delta_cm'] for e in ev if e.get('event')=='game_native_minute_altitude']
   print("Native altitude deltas (cm):",samples,flush=True)
   self.assertGreaterEqual(len(samples),4)
   self.assertTrue(any(v>=500 for v in samples),samples)
   self.assertTrue(any(v<=-500 for v in samples),samples)
   # Run fresh processes and native command 03 twice. No Python HUD or RAM
   # inspection is used to establish that the changes actually reached EEPROM.
   results=[]
   for index in range(2):
    out=p/f'read-{index}'
    subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','altitude','--eeprom-in',str(image),'--output',str(out)],check=True,capture_output=True,timeout=20)
    report=json.loads((out/'report.json').read_text());self.assertTrue(report['passed'])
    data=bytes.fromhex(report['operations'][0]['hex']);self.assertEqual(len(data),10080)
    # Command 03 reads newest-first. Before the FC resume marker are six
    # date/time bytes. Zero history uses count,00 pairs; a run length must not
    # be mistaken for an altitude. Match SaveHeight's RLE and signed decoding.
    from sync_capture import decode_recent
    decoded=decode_recent(data,'altitude')['values_newest_first']
    self.assertEqual(decoded,[int(v/100) for v in reversed(samples)])
    print("EEPROM altitude samples (m):",decoded,flush=True)
    self.assertTrue(any(v>=5 for v in decoded),(decoded,data[:32].hex()))
    self.assertTrue(any(v<=-5 for v in decoded),(decoded,data[:32].hex()))
    results.append(data)
   self.assertEqual(*results)
