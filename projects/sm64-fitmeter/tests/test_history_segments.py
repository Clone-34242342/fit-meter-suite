"""Wii U's original segment parser must reach activity saved before a restart.
Opt-in private game ELF; no game code, save or physical capture is bundled.
"""
import importlib.util,json,os,subprocess,sys,tempfile,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];LAB=ROOT.parent/'fitmeter-rl78-lab'
sys.path[:0]=[str(ROOT),str(LAB)]
from bridge import Firmware
from replay import DEFAULT_FIRMWARE
READY=(DEFAULT_FIRMWARE.exists() and Path(os.environ.get('FITMETER_GAME_ELF','/nonexistent')).is_file()
       and importlib.util.find_spec('unicorn') is not None and importlib.util.find_spec('elftools') is not None)
@unittest.skipUnless(READY,'Requires private FITMETER_GAME_ELF, firmware, Unicorn and pyelftools')
class HistorySegments(unittest.TestCase):
 def test_original_game_parser_reaches_both_sessions(self):
  from game_history_replay import probe
  from sync_capture import decode_recent
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);image=p/'meter.bin'
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','pairing','--eeprom-in',str(ROOT/'assets/initial-meter.eeprom.bin'),'--eeprom-out',str(image),'--output',str(p/'pair')],check=True,capture_output=True,timeout=30)
   wanted={2:[],3:[],4:[]}
   for stage in range(2):
    class Clock(datetime):
     @classmethod
     def now(cls,tz=None):return cls(2026,10,31,17,stage*10,0,tzinfo=tz)
    with patch('bridge.datetime',Clock),(p/f'{stage}.jsonl').open('w') as events:
     f=Firmware(image,events)
     try:
      f.configure(False,True)
      for i in range(3):
       f.command(f'game {stage*300+(i+1)*100} 800 2 {101325-i*100} 220 800')
       for _ in range(6):f.command('tick 10000')
      f.command('checkpoint')
     finally:f.close()
    out=p/f'read-{stage}'
    subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','sync-dump','--eeprom-in',str(image),'--output',str(out)],check=True,capture_output=True,timeout=30)
    report=json.loads((out/'report.json').read_text());self.assertTrue(report['passed'])
    for cmd,kind in ((2,'mets'),(3,'altitude'),(4,'activity_tags')):
     raw=bytes.fromhex(next(r['hex'] for r in report['operations'] if r['cmd']==cmd))
     wanted[cmd].insert(0,decode_recent(raw,kind)['values_newest_first'])
     segments=probe(raw,cmd,Clock.now())
     self.assertFalse([s for s in segments if 'error' in s],segments)
     self.assertEqual(len(segments),stage+1,'Original Wii U dispatcher stopped before an older session')
     actual=[decode_recent(bytes.fromhex(s['hex']),kind)['values_newest_first'] for s in segments]
     self.assertEqual(actual,wanted[cmd],(cmd,segments))
     for s in segments:datetime(2000+s['date'][0],*s['date'][1:])
   print('Original Wii U parser preserved both sessions in MET, altitude and tag streams',flush=True)
if __name__=='__main__':unittest.main()
