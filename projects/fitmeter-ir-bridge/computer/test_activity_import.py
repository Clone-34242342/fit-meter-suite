"""Native-ROM estimate export; verify hour placement, RLE, restart and profile safety."""
import os,json,subprocess,sys,tempfile,unittest
from pathlib import Path
B=Path(__file__).resolve().parents[1];LAB=B.parent/'fitmeter-rl78-lab';sys.path.insert(0,str(LAB));from replay import DEFAULT_FIRMWARE
class ActivityImport(unittest.TestCase):
 def test_native_hourly_graph_and_restart(self):
  if not DEFAULT_FIRMWARE.exists():self.skipTest('Original ROM required')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);binary=p/'port';src=B/'3ds/source/rl78';save=p/'meter.bin'
   subprocess.run(['cc','-O2','-I'+str(B/'3ds/source'),'-I'+str(src/'vendor'),str(B/'tests/engine_adapter_smoke.c'),*[str(src/n) for n in ['engine.c','memory.c','cpu.c','rl78.c','rl78-decode.c']],'-o',str(binary)],check=True,capture_output=True)
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','recorded-setup','--registration-manifest',str(LAB/'assets/little-mac/registration.json'),'--eeprom-out',str(save),'--output',str(p/'profile')],check=True,capture_output=True)
   original=save.read_bytes();previous=None
   for i,(kind,minutes,expected) in enumerate([('yes',120,bytes([10])*60+bytes([2])*60),('yes',120,bytes([10])*60+bytes([2])*60),('change',120,bytes([8])*60+bytes([2])*60),('zero',120,bytes([60,0])+bytes([2])*60),('yes',1,bytes([20]))]):
    if i==2:
     base=Path(str(save)+'.3ds-activity-base');base.rename(Path(str(base)+'.bak'))
    run=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(save),'--eeprom-out',str(save),'--clock','2026-10-30T02:00:00','--max-steps','1000000000000'],env={**os.environ,'FM_SYSTEM_HOURS':kind,'FM_SYSTEM_STEPS':str(600+(0 if kind=='zero' else 2400 if kind=='change' else 3000)),'FM_HISTORY_MINUTE':str(minutes),'FM_PRESSURE_TEST':'1'},capture_output=True,text=True,check=True,timeout=20)
    events=[json.loads(x) for x in run.stdout.splitlines()];ready=[e for e in events if e['event']=='activity_history_ready'];self.assertEqual(len(ready),1);self.assertEqual(ready[0]['minutes'],minutes)
    # Only the MET region may differ from a run using the same original inputs.
    self.assertEqual(save.read_bytes()[32500:32509],original[32500:32509]);self.assertEqual(save.read_bytes()[:3200],original[:3200])
    out=p/f'read-{i}';subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','activity','--eeprom-in',str(save),'--output',str(out)],check=True,capture_output=True,timeout=20)
    r=json.loads((out/'report.json').read_text());self.assertTrue(r['passed']);data=bytes.fromhex(r['operations'][0]['hex'])
    self.assertEqual(data[:len(expected)],expected)
    # Native startup now preserves the existing clock-resume record. It follows
    # the estimated minutes and is metadata, not seven extra activity samples.
    tail=data[len(expected):len(expected)+16]
    self.assertEqual(tail[3:7],bytes([30,10,26,0xfc]),'Retain the original date/resume footer')
    self.assertEqual(tail[7:],b'\xff'*9,'No estimated samples may extend beyond the requested minutes')
    if previous is not None and i==1:self.assertEqual(data,previous)
    previous=data
   # A corrupt baseline must disable graph replacement instead of discarding it.
   base=Path(str(save)+'.3ds-activity-base');base.write_bytes(b'broken')
   run=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(save),'--eeprom-out',str(save),'--clock','2026-10-30T02:00:00','--max-steps','1000000000000'],env={**os.environ,'FM_SYSTEM_HOURS':'yes','FM_PRESSURE_TEST':'1'},capture_output=True,text=True,check=True,timeout=20)
   errors=[json.loads(x) for x in run.stdout.splitlines() if '"event":"activity_history_baseline_error"' in x];self.assertEqual(len(errors),1)
