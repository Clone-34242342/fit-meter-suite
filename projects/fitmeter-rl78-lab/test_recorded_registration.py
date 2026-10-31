"""Local capture/profile regression; no physical IR or 3DS networking."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from recorded_registration import DEFAULT_PROFILE,load_profile
from replay import ROOT
class Tests(unittest.TestCase):
 @unittest.skipUnless(DEFAULT_PROFILE.exists(),'Personal captured profile is local and excluded from public bundles')
 def test_profile_native_registration_and_readback(self):
  obj=load_profile();self.assertEqual(len(obj['writes']),64);self.assertEqual(set(obj['game_asset_fallback_banks']),{5,6,8,29,48})
  self.assertTrue(all(w['source']=='CRC-valid GamePad capture' for w in obj['writes'] if w['command'] in (0x80,0x83,0x84,0x85)))
  with tempfile.TemporaryDirectory() as td:
   td=Path(td);run=subprocess.run([sys.executable,str(ROOT/'meter_control.py'),'little-mac','--image',str(td/'meter.bin'),'--output',str(td/'operation')],capture_output=True,text=True,check=True,timeout=30)
   r=json.loads(run.stdout.splitlines()[-1]);self.assertTrue(r['passed']);self.assertEqual(r['registration_profile'],'Little Mac');self.assertTrue(r['display_assets_initialized']);self.assertEqual(r['identity'][-2:],'00')
   readback=json.loads((td/'operation/little-mac-native-readback.json').read_text());self.assertTrue(readback['passed']);self.assertTrue(all(c['passed'] for c in readback['portrait_checks']))
   self.assertTrue(list((td/'snapshots').glob('*before-little-mac*')))
if __name__=='__main__':unittest.main()
