#!/usr/bin/env python3
"""Native-firmware LCD/PWM regression; assertions do not draw replacement text."""
import json,subprocess,sys,unittest
from pathlib import Path
from peripherals import LCD,pwm_pcm
from replay import ROOT,DEFAULT_FIRMWARE
class Tests(unittest.TestCase):
    def test_plane_addressing_power_and_inverse(self):
        l=LCD();l.transfer(False,bytes.fromhex('b11203'));l.transfer(True,b'\x01\x02')
        self.assertEqual(l.column,72);self.assertEqual(l.pixels(raw=True)[8*96+35],1);self.assertEqual(l.pixels(raw=True)[9*96+35],2)
        self.assertFalse(any(l.pixels()));l.transfer(False,b'\xaf');self.assertEqual(l.pixels()[8*96+35],1)
        l.transfer(False,b'\xa7');self.assertEqual(l.pixels()[8*96+35],2)
    def test_native_debug_screen_and_tone(self):
        out=ROOT/'results/lcd-audio';out.mkdir(parents=True,exist_ok=True)
        p=subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--debugger','--eeprom-out',str(out/'synthetic-eeprom.bin'),'--output',str(out)],input='step 10000\n'*18+'quit\n',text=True,capture_output=True,check=True,timeout=30)
        events=[json.loads(x) for x in p.stdout.splitlines()];l=LCD();writes=[e for e in events if e.get('event')=='lcd_bus']
        for e in writes:l.transfer(e['data'],bytes.fromhex(e['hex']))
        # Font bytes for "Ver " emitted by the real renderer, rather than inferred text.
        self.assertGreater(len(writes),150);self.assertEqual(l.ram[:8].hex(),'00000e0e30300e0e')
        self.assertGreater(sum(v!=0 for v in l.pixels(raw=True)),500)
        p=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','buzzer','--subcommand','24','--max-steps','2000'],capture_output=True,text=True,check=True)
        tone=next(e for e in map(json.loads,p.stdout.splitlines()) if e.get('event')=='buzzer_pwm')
        self.assertEqual(tone['period'],15289);self.assertEqual(tone['duty_ticks'],7644)
        pcm,_=pwm_pcm(8000000/tone['period'],tone['duty_ticks']/tone['period'],4800)
        self.assertEqual(len(pcm),9600);self.assertNotEqual(pcm,bytes(len(pcm)))
        (out/'lcd-ram.bin').write_bytes(l.ram)
        (out/'peripheral-report.json').write_text(json.dumps({'lcd_bus_transfers':len(writes),'actual_firmware_pixels':True,'native_tone':tone,'clock_rate_calibrated':False,'sensor_values_valid':False},indent=2)+'\n')
if __name__=='__main__':unittest.main()
