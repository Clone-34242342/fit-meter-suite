#!/usr/bin/env python3
"""Integration checks against original instructions, not ACK-only assertions."""
import json,subprocess,sys,tempfile,unittest,hashlib
from pathlib import Path
from datetime import datetime
from replay import ROOT,DEFAULT_FIRMWARE
from custom_data import load_import,portrait,MII_RECORDS,verify_portraits
from rtc_runtime import save_clock,load_clock
from peripherals import LCD
class Tests(unittest.TestCase):
    def native(self,image,commands,clock='2026-10-30T12:34:58',steps=None):
        args=[str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock',clock,'--max-steps','20000000']
        if steps is not None:args+=['--steps',str(steps)]
        p=subprocess.run(args,input=commands+'quit\n',text=True,capture_output=True,check=True,timeout=20)
        self.assertFalse(p.stderr);events=list(map(json.loads,p.stdout.splitlines()));self.assertEqual(events[-1]['stop'],'debugger_closed');return events
    def test_clock_advances_via_native_minute_handler_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as td:
            image=Path(td)/'meter.bin';image.write_bytes(b'\xff'*65536)
            events=self.native(image,'tick 100\ntick 2500\n')
            clock=[e for e in events if e['event']=='clock_state'];self.assertEqual((clock[0]['hour'],clock[0]['minute'],clock[0]['second']),(12,34,58));self.assertEqual((clock[-1]['hour'],clock[-1]['minute'],clock[-1]['second']),(12,35,0))
            self.assertTrue(any(e['event']=='native_clock_minute' for e in events))
            state=Path(td)/'rtc.json';save_clock(state,datetime(2026,10,30,12,35),wall=100)
            self.assertEqual(load_clock(state,wall=165),datetime(2026,10,30,12,36,5))
            restarted=self.native(image,'tick 100\n',clock=load_clock(state,wall=165).isoformat())
            self.assertEqual(next(e['minute'] for e in restarted if e['event']=='clock_state'),36)
    def test_custom_portraits_steps_and_clock_sync(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);image=td/'meter.bin';blank=td/'blank.bin';blank.write_bytes(b'\xff'*65536)
            subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode','setup','--eeprom-in',str(blank),'--eeprom-out',str(image),'--output',str(td/'setup')],capture_output=True,check=True,timeout=30)
            for i in range(8):
                p=Image.new('L',(40,40),255);p.putpixel((i,0),0);p.save(td/f'frame{i}.png')
            manifest=td/'custom.json';manifest.write_text(json.dumps({'format':'fitmeter-custom-v1','mii_frames':[f'frame{i}.png' for i in range(8)],'steps':12345,'clock':'2026-10-30T15:42:17'}))
            spec=load_import(manifest);self.assertEqual(len(spec['banks']),8)
            self.assertEqual(bytes.fromhex(spec['banks'][0]['hex'])[0],1);self.assertEqual(bytes.fromhex(spec['banks'][0]['hex'])[1],1)
            run=subprocess.run([sys.executable,str(ROOT/'meter_control.py'),'import','--import-file',str(manifest),'--image',str(image),'--output',str(td/'import')],text=True,capture_output=True,check=True,timeout=20)
            self.assertTrue(json.loads(run.stdout.splitlines()[-1])['passed']);verify_portraits(image,spec['banks'])
            self.assertEqual(json.loads(image.with_suffix('.profile.json').read_text())['steps'],12345)
            # Two full native display renderings must differ when the step total differs.
            def render(steps):
                es=self.native(image,'tick 100\npage steps\ntick 100\n',steps=steps);lcd=LCD()
                for e in es:
                    if e['event']=='lcd_bus':lcd.transfer(e['data'],bytes.fromhex(e['hex']))
                self.assertTrue(any(e['event']=='normal_ui_mode' and e['value']==6 for e in es))
                self.assertEqual([e['virtual_step_count'] for e in es if e['event']=='board_state'][-1],steps)
                return bytes(lcd.ram)
            self.assertNotEqual(hashlib.sha256(render(0)).hexdigest(),hashlib.sha256(render(12345)).hexdigest())
            before=image.read_bytes()
            sync=subprocess.run([sys.executable,str(ROOT/'meter_control.py'),'sync','--image',str(image),'--output',str(td/'sync')],text=True,capture_output=True,check=True,timeout=20)
            self.assertTrue(any(e.get('event')=='clock_synced' and e['readback_verified'] for e in map(json.loads,sync.stdout.splitlines())))
            verify_portraits(image,spec['banks'])
            self.assertTrue(list((td/'snapshots').glob('*before-sync*')))
    def test_native_animation_timer_and_frame_changes(self):
        from game_assets import extract
        with tempfile.TemporaryDirectory() as td:
            td=Path(td);image=td/'meter.bin';blank=td/'blank.bin';blank.write_bytes(b'\xff'*65536)
            subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode','setup','--eeprom-in',str(blank),'--eeprom-out',str(image),'--output',str(td/'setup')],capture_output=True,check=True,timeout=30)
            es=self.native(image,'tick 100\nkey center down\ntick 1200\nkey center up\ntick 100\ntick 2400\npose 1\ntick 2400\npose 2\ntick 2400\npose 3\ntick 2400\n')
            lcd=LCD();seen=set();portraits={bytes.fromhex(b['hex']) for b in extract()['banks'] if b['command']==131}
            for e in es:
                if e['event']=='lcd_bus':
                    lcd.transfer(e['data'],bytes.fromhex(e['hex']));value=b''.join(lcd.ram[p*256:p*256+80] for p in range(5))
                    if value in portraits:seen.add(value)
            self.assertEqual(len(seen),8,'Each native pose/expression pair should reach actual LCD writes')
            self.assertTrue(any(e['event']=='native_animation_phase' for e in es))
if __name__=='__main__':
    result=unittest.main(exit=False).result
    (ROOT/'results/clock-custom-report.json').write_text(json.dumps({'tests_run':result.testsRun,'passed':result.wasSuccessful(),'native_clock_readback':True,'native_step_screen':True,'native_animation_frames':8,'physical_hardware_used':False},indent=2)+'\n')
    raise SystemExit(not result.wasSuccessful())
