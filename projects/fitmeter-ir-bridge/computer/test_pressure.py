"""Check native ROM pressure compensation and altitude on both execution adapters."""
from pathlib import Path
import subprocess,tempfile,unittest,json,os,sys
B=Path(__file__).resolve().parents[1];LAB=B.parent/'fitmeter-rl78-lab'
sys.path.insert(0,str(LAB));from replay import DEFAULT_FIRMWARE
class Pressure(unittest.TestCase):
 def test_register_model(self):
  with tempfile.TemporaryDirectory() as td:
   binary=Path(td)/'sensor'
   subprocess.run(['cc','-O2','-fsanitize=undefined,address','-I'+str(B/'3ds/source'),str(B/'tests/test_pressure_model.c'),'-o',str(binary)],check=True,capture_output=True)
   subprocess.run([str(binary)],check=True,capture_output=True)
 def test_original_firmware_pressure_and_altitude(self):
  if not DEFAULT_FIRMWARE.exists():self.skipTest('Original firmware required')
  with tempfile.TemporaryDirectory() as td:
   folder=Path(td);binary=folder/'port';src=B/'3ds/source/rl78';save=folder/'meter.bin'
   subprocess.run(['cc','-O2','-I'+str(B/'3ds/source'),'-I'+str(src/'vendor'),str(B/'tests/engine_adapter_smoke.c'),*[str(src/n) for n in ['engine.c','memory.c','cpu.c','rl78.c','rl78-decode.c']],'-o',str(binary)],check=True,capture_output=True)
   subprocess.run(['make','-C',str(LAB)],check=True,capture_output=True)
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','recorded-setup','--registration-manifest',str(LAB/'assets/little-mac/registration.json'),'--eeprom-out',str(save),'--output',str(folder/'profile')],check=True,capture_output=True)
   observed={}
   for adapter in (binary,LAB/'fitmeter-lab'):
    altitudes=[]
    for pa in (101325,90000,70000):
     command=[str(adapter),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(save),'--clock','2026-10-30T21:00:00','--max-steps','1000000000000','--pressure-pa',str(pa)]
     keys='tick 100\nkey center down\ntick 1400\nkey center up\ntick 500\nkey right down\ntick 200\nkey right up\ntick 800\nquit\n'
     run=subprocess.run(command,input=keys if adapter!=binary else None,text=True,capture_output=True,check=True,timeout=20,env={**os.environ,'FM_PRESSURE_TEST':'1'})
     events=[json.loads(x) for x in run.stdout.splitlines()]
     compensated=[e for e in events if e['event']=='native_pressure'];self.assertTrue(compensated)
     for e in compensated:self.assertLessEqual(abs(e['pascals']-pa),5);self.assertEqual(e['temperature_tenths_c'],150)
     display=[e['value'] for e in events if e['event']=='native_altitude_display'];self.assertTrue(display)
     self.assertNotIn(9999,display);altitudes.append(display[-1])
    self.assertLessEqual(abs(altitudes[0]),2)
    self.assertTrue(2700<altitudes[1]<3500,altitudes)
    self.assertTrue(8500<altitudes[2]<9500,altitudes)
    observed[adapter.name]=altitudes
   self.assertEqual(observed[binary.name],observed['fitmeter-lab'])
