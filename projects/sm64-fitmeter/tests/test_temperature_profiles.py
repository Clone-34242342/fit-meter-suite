import json,re,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bridge import TEMPERATURE_PROFILES,environment
from display_units import repair_temperature_units

class TemperatureTests(unittest.TestCase):
 def test_every_engine_gameplay_area_has_an_explicit_temperature(self):
  self.assertEqual(len(TEMPERATURE_PROFILES),46)
  actual={(p['course'],p['area']) for p in TEMPERATURE_PROFILES}
  self.assertEqual(len(actual),46)
  engine=ROOT.parents[1]/'work/sm64coopdx'
  if not engine.exists():self.skipTest('Pinned engine source not present')
  expected=set()
  for line in (engine/'levels/level_defines.h').read_text().splitlines():
   if line.startswith('DEFINE_LEVEL('):
    name=line.split(',')[3].strip()
    source=(engine/f'levels/{name}/script.c').read_text()
    expected.update((name,int(a)) for a in re.findall(r'\bAREA\(/\*index\*/ (\d+)',source))
  self.assertEqual(actual,expected)
 def test_temperatures_are_applied_per_area_with_cold_snow_and_hot_volcano(self):
  for p in TEMPERATURE_PROFILES:
   c=environment(p['level'],p['area'],0)[1]/10
   self.assertAlmostEqual(c*1.8+32,p['base_f'],delta=.09)
  self.assertLess(environment(5,1,0)[1],0)
  self.assertLess(environment(5,2,0)[1],0)
  self.assertLess(environment(10,1,0)[1],0)
  self.assertLess(environment(10,2,0)[1],0)
  self.assertGreater(environment(22,2,0)[1],environment(22,1,0)[1])
  self.assertNotEqual(environment(8,1,0)[1],environment(8,2,0)[1])
 def test_celsius_starter_repair_changes_only_one_byte_and_preserves_backup(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'meter.bin';data=bytearray((ROOT/'assets/initial-meter.eeprom.bin').read_bytes());data[0x7f68]=0;p.write_bytes(data)
   result=repair_temperature_units(p)
   self.assertEqual([i for i,(a,b) in enumerate(zip(data,p.read_bytes())) if a!=b],[0x7f68])
   self.assertEqual(p.read_bytes()[0x7f68],1)
   self.assertEqual(Path(result['backup']).read_bytes(),bytes(data))
   self.assertIsNone(repair_temperature_units(p))
 def test_custom_unit_artwork_is_not_relabelled(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'meter.bin';data=bytearray((ROOT/'assets/initial-meter.eeprom.bin').read_bytes());data[0x7f68]=0;data[0x1604]^=1;p.write_bytes(data)
   self.assertIsNone(repair_temperature_units(p));self.assertEqual(p.read_bytes(),bytes(data))
if __name__=='__main__':unittest.main()
