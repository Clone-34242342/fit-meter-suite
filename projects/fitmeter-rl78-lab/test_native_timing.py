"""Check a full modeled minute through original interval ISR/main code."""
import json,subprocess,tempfile,unittest
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE
class Tests(unittest.TestCase):
 def test_sixty_five_seconds_and_native_button_cadence(self):
  with tempfile.TemporaryDirectory() as td:
   image=Path(td)/'erased.bin';image.write_bytes(b'\xff'*65536)
   p=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T12:34:00','--max-steps','30000000'],input='tick 1000\n'*65+'quit\n',text=True,capture_output=True,check=True,timeout=20)
   es=[json.loads(l) for l in p.stdout.splitlines()]
   self.assertEqual(es[-1]['stop'],'debugger_closed')
   clocks=[e for e in es if e['event']=='clock_state']
   self.assertEqual((clocks[-1]['hour'],clocks[-1]['minute']),(12,35))
   minute=next(e for e in clocks if e['minute']==35)
   self.assertTrue(59900<=minute['virtual_ms']<=61000,minute)
   polls=[e['virtual_ms'] for e in es if e['event']=='native_button_sample']
   self.assertGreater(len(polls),1300)
   self.assertTrue(all(b-a in (46,47) for a,b in zip(polls,polls[1:])))
if __name__=='__main__':unittest.main()
