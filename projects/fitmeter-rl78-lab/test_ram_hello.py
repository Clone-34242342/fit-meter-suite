"""Run original custom instructions on the RL78 core; no physical I/O."""
import hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
from peripherals import LCD
from replay import DEFAULT_FIRMWARE,ROOT
@unittest.skipUnless(DEFAULT_FIRMWARE.exists(),'Original firmware required for LCD driver calls')
class RamHello(unittest.TestCase):
 def test_custom_ram_instructions_drive_native_lcd_without_storage_writes(self):
  digest=hashlib.sha256(DEFAULT_FIRMWARE.read_bytes()).hexdigest()
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);image=p/'eeprom.bin';image.write_bytes(b'\xff'*65536)
   result=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--clock','2026-11-01T12:00:00','--eeprom-in',str(image),'--eeprom-out',str(p/'out.bin'),'--trace',str(p/'trace.jsonl'),'--instructions','--max-steps','10000000'],input='tick 200\npayload hello\nquit\n',text=True,capture_output=True,check=True,timeout=20)
   events=[json.loads(l) for l in result.stdout.splitlines()];start=next(i for i,e in enumerate(events)if e['event']=='ram_payload_loaded');after=events[start:]
   done=[e for e in after if e['event']=='ram_payload_complete'];self.assertEqual(len(done),1)
   self.assertFalse(done[0]['ir_execution_proven']);self.assertEqual(done[0]['loader'],'offline-debugger')
   self.assertFalse(any(e['event']=='virtual_eeprom_write' for e in after))
   lcd=LCD()
   for e in after:
    if e['event']=='lcd_bus':lcd.transfer(e['data'],bytes.fromhex(e['hex']))
   pixels=lcd.pixels();self.assertTrue(lcd.enabled)
   self.assertEqual(sum(v>0 for v in pixels),151)
   self.assertTrue(all(v==0 for y in list(range(24))+list(range(31,64)) for v in pixels[y*96:(y+1)*96]))
   pcs={json.loads(l)['pc'] for l in (p/'trace.jsonl').read_text().splitlines() if '"event":"step"' in l}
   self.assertIn(0xffb08,pcs);self.assertIn(0x8231,pcs);self.assertIn(0x829a,pcs)
   self.assertEqual(hashlib.sha256(DEFAULT_FIRMWARE.read_bytes()).hexdigest(),digest)
if __name__=='__main__':unittest.main()
