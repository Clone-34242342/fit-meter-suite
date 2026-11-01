"""Cold-start actual 3DS engine using one EEPROM file and the hardware clock.
Set FITMETER_RESTORE_FIXTURE to a private save; it is never modified or bundled.
"""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timedelta
ROOT=Path(__file__).resolve().parents[1];LAB=ROOT.parent/'fitmeter-rl78-lab'
sys.path.insert(0,str(LAB));from replay import DEFAULT_FIRMWARE
@unittest.skipUnless(os.environ.get('FITMETER_RESTORE_FIXTURE'),'Set FITMETER_RESTORE_FIXTURE to an EEPROM for cold-start regression')
class ColdRestore(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.p=Path(cls.tmp.name);cls.binary=cls.p/'engine'
  src=ROOT/'3ds/source/rl78';subprocess.run(['cc','-O2','-I'+str(ROOT/'3ds/source'),'-I'+str(src/'vendor'),str(ROOT/'tests/engine_adapter_smoke.c'),*[str(src/n) for n in ('engine.c','memory.c','cpu.c','rl78.c','rl78-decode.c')],'-o',str(cls.binary)],check=True,capture_output=True)
  cls.fixture=Path(os.environ['FITMETER_RESTORE_FIXTURE']);cls.original=cls.fixture.read_bytes();assert len(cls.original)==65536
  cls.clock=os.environ.get('FITMETER_RESTORE_CLOCK','2026-10-31T03:26:00')
 @classmethod
 def tearDownClass(cls):
  assert cls.fixture.read_bytes()==cls.original,'Never modify the user fixture'
  cls.tmp.cleanup()
 def read(self,image,mode):
  out=self.p/(image.name+'-'+mode);subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode',mode,'--eeprom-in',str(image),'--output',str(out)],check=True,capture_output=True,timeout=20)
  report=json.loads((out/'report.json').read_text());self.assertEqual(report['connect_result'],0);self.assertEqual(report['operations'][0]['result'],0)
  return bytes.fromhex(report['operations'][0]['hex'])
 def boot(self,source,target,clock=None):
  env={k:v for k,v in os.environ.items() if k not in ('FM_SYSTEM_STEPS','FM_SYSTEM_HOURS','FM_HISTORY_MINUTE')}
  env.update(FM_PRESSURE_TEST='1',FM_RESTORE_ONLY='1')
  result=subprocess.run([str(self.binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(source),'--eeprom-out',str(target),'--clock',clock or self.clock,'--max-steps','1000000000000'],env=env,check=True,capture_output=True,text=True,timeout=20)
  events=[json.loads(l) for l in result.stdout.splitlines()];restored=[e for e in events if e['event']=='eeprom_startup_restore']
  self.assertEqual(len(restored),1);self.assertFalse(any(e['event']=='system_steps_applied' for e in events))
  self.assertFalse(any(e['event']=='ir_clock' and e.get('enabled') for e in events))
  return restored[0],events
 def test_seven_cold_boots_totals_history_and_identity(self):
  source=self.p/'input.bin';source.write_bytes(self.original)
  steps=int.from_bytes(self.read(source,'steps')[:2],'big');cal=int.from_bytes(self.read(source,'calories')[:2],'big')
  self.assertGreater(steps,0);self.assertGreater(cal,0)
  # Original 3FF5 may close a segment and create a new empty current
  # segment. Preserve the entire existing compressed sample sequence, wherever
  # the native reader places that historical segment after reopening.
  protected={}
  for mode in ('activity','altitude'):
   raw=self.read(source,mode)
   end=next((i for i,v in enumerate(raw) if v>=252),len(raw))
   if end<len(raw) and raw[end] in (252,253):end=max(0,end-6)
   protected[mode]=raw[:end]
   self.assertTrue(protected[mode])
  for i in range(7):
   target=self.p/f'boot-{i}.bin';r,events=self.boot(source,target)
   self.assertEqual((r['steps'],r['calories']),(steps,cal),i)
   self.assertEqual(r['calorie_accumulator_q10'],cal*1024,i)
   self.assertEqual(int.from_bytes(self.read(target,'steps')[:2],'big'),steps,i)
   self.assertEqual(int.from_bytes(self.read(target,'calories')[:2],'big'),cal,i)
   b=target.read_bytes();self.assertEqual(b[:0x8512],self.original[:0x8512],'Identity, portraits and user records must survive')
   for mode in ('activity','altitude'):
    self.assertIn(protected[mode],self.read(target,mode),'Existing encoded minute samples must survive in the native history')
   source=target
  self.assertEqual(len(self.read(source,'activity')),10080);self.assertEqual(len(self.read(source,'altitude')),10080)
 def test_next_day_resets_totals_and_keeps_old_history(self):
  source=self.p/'yesterday.bin';source.write_bytes(self.original);target=self.p/'next-day.bin'
  old_steps=int.from_bytes(self.read(source,'steps')[:2],'big')
  tomorrow=(datetime.fromisoformat(self.clock)+timedelta(days=1)).isoformat();r,_=self.boot(source,target,tomorrow)
  self.assertEqual((r['steps'],r['calories']),(0,0));self.assertEqual(r['calorie_accumulator_q10'],0);self.assertEqual(int.from_bytes(self.read(target,'steps')[:2],'big'),0)
  self.assertIn(old_steps.to_bytes(2,'little'),target.read_bytes()[0xd44a:0xd4c2])
 def test_empty_save_never_restores_ff_as_a_total(self):
  source=self.p/'empty.bin';source.write_bytes(b'\xff'*65536);r,_=self.boot(source,self.p/'empty-out.bin')
  self.assertEqual((r['steps'],r['calories']),(0,0))
if __name__=='__main__':unittest.main()
