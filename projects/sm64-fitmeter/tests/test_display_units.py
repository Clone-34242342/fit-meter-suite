import json,sys,tempfile,shutil,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bridge import Firmware,read_options
class DisplayUnitTests(unittest.TestCase):
 def test_persisted_independent_units(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'meter-options.txt';p.write_text('0 1 1 1\n');o=read_options(td)
   self.assertEqual((o['temperature_unit'],o['height_unit']),('fahrenheit','feet'))
   p.write_text('1 0 1 0\n');o=read_options(td);self.assertEqual((o['temperature_unit'],o['height_unit']),('fahrenheit','metres'))
 def test_native_number_unit_art_and_corrected_feet_change_together(self):
  with tempfile.TemporaryDirectory() as td:
   folder=Path(td);image=folder/'meter.bin';shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
   with (folder/'events').open('w') as events:
    f=Firmware(image,events)
    try:
     for c in ['tick 200','key center down','tick 100','key center up','tick 100','key center down','tick 1400','key center up','tick 200']:f.command(c)
     f.configure(False,True,'celsius','metres');f.command('game 0 100 0 101325 0');f.command('tick 2000');f.command('page 10');f.command('tick 300');celsius_pixels=bytes(f.last_pixels)
     f.command('checkpoint');data=image.read_bytes();self.assertEqual(data[0x7f68],1);self.assertEqual(data[0x167c:0x16b8],(ROOT/'assets/units/temperature-metric.bin').read_bytes())
     f.configure(False,True,'fahrenheit','feet');f.command('tick 300');self.assertNotEqual(bytes(f.last_pixels),celsius_pixels)
     f.command('checkpoint');data=image.read_bytes();self.assertEqual(data[0x7f68],0);self.assertEqual(data[0x7f6a],0);self.assertEqual(data[0x167c:0x16b8],(ROOT/'assets/units/temperature-us.bin').read_bytes());self.assertEqual(data[0x4440:0x447c],(ROOT/'assets/units/height-us.bin').read_bytes())
     f.command('game 0 100 0 90000 0');f.command('tick 1500');f.command('page 8');f.command('tick 300')
     f.configure(False,True,'celsius','metres');f.command('tick 300');f.command('checkpoint');data=image.read_bytes();self.assertEqual(data[0x7f6a],1);self.assertEqual(data[0x4440:0x447c],(ROOT/'assets/units/height-metric.bin').read_bytes())
    finally:f.close()
   es=[json.loads(l) for l in (folder/'events').read_text().splitlines()]
   temps=[e for e in es if e['event']=='native_temperature_display']
   self.assertTrue(any(e['celsius']==1 and abs(e['value'])<=1 for e in temps),temps)
   self.assertTrue(any(e['celsius']==0 and abs(e['value']-320)<=2 for e in temps),temps)
   corrected=[e for e in es if e['event']=='host_corrected_feet'];self.assertTrue(corrected)
   # 90000 Pa gives roughly 988 m; original *3 would display about 2964 ft.
   feet=corrected[-1]['value'];self.assertTrue(3200<feet<3300,feet)
if __name__=='__main__':unittest.main()
