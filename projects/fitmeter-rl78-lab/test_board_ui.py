#!/usr/bin/env python3
"""Original-instruction UI, long-hold, factory sequencer and persistent-control tests."""
import argparse,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE
BINARY=ROOT/'fitmeter-lab'
class BoardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=tempfile.TemporaryDirectory();td=Path(cls.fixture.name);blank=td/'blank';blank.write_bytes(b'\xff'*65536);image=td/'meter'
        subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode','setup','--eeprom-in',str(blank),'--eeprom-out',str(image),'--output',str(td/'setup')],capture_output=True,check=True)
        cls.registered=image.read_bytes()
    @classmethod
    def tearDownClass(cls):cls.fixture.cleanup()
    def test_factory_image_starts_registration_screen(self):
        es=self.native('normal','tick 300\n')
        self.assertEqual([e['value'] for e in es if e.get('event')=='normal_ui_mode'],[2])
    def native(self,scenario,commands,page='sensor',saved=None):
        with tempfile.TemporaryDirectory(prefix='fitmeter-board-test-') as td:
            image=Path(td)/'eeprom.bin';image.write_bytes(saved if saved is not None else bytes([255])*65536)
            if scenario=='normal':args=[str(BINARY),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--eeprom-out',str(image),'--max-steps','10000000']
            else:args=[sys.executable,str(ROOT/'bridge_replay.py'),'--binary',str(BINARY),'--debugger','--board-ui','--debug-page',page,'--eeprom-in',str(image),'--eeprom-out',str(image),'--output',str(Path(td)/'run')]
            p=subprocess.run(args,input=commands+'quit\n',text=True,capture_output=True,timeout=15,check=True)
            self.assertFalse(p.stderr,p.stderr);return [json.loads(line) for line in p.stdout.splitlines()]
    def test_native_sleep_short_press_and_long_hold(self):
        es=self.native('normal','tick 100\nkey center down\ntick 100\nkey center up\ntick 100\nkey center down\ntick 1200\nkey center up\ntick 100\nsleep\ntick 100\nkey center down\ntick 1200\nkey center up\ntick 100\n',saved=self.registered)
        modes=[e['value'] for e in es if e.get('event')=='normal_ui_mode']
        self.assertEqual(modes,[18,17,9,18,9])
        self.assertFalse(any(e.get('event') in ('live_sensor_entry','factory_entry','captured_ir_transmit') for e in es))
        # A short press is released before the first native wake transition.
        first_wake=next(i for i,e in enumerate(es) if e.get('event')=='normal_ui_mode' and e['value']==9)
        self.assertGreater(sum(e.get('event')=='button' for e in es[:first_wake]),2)
    def test_sensor_buttons_and_both_side_hold(self):
        es=self.native('debug','tick 500\nkey left down\ntick 100\nkey left up\ntick 100\nkey right down\ntick 100\nkey right up\ntick 100\nkey center down\ntick 100\nkey center up\ntick 100\nkey left down\nkey right down\ntick 600\nkey left up\nkey right up\ntick 100\n')
        values=[e['value'] for e in es if e.get('event')=='firmware_button_event' and e['value']]
        self.assertTrue({1,2,3,6}.issubset(values),values)
        self.assertEqual([e['value'] for e in es if e.get('event')=='sensor_refresh_state'][:3],[1,0,1])
    def test_factory_native_navigation_audio_and_stop(self):
        es=self.native('debug','tick 200\nkey center down\ntick 100\nkey center up\ntick 1000\nkey left down\nkey right down\ntick 100\nkey left up\nkey right up\ntick 500\n',page='factory')
        self.assertEqual([e['value'] for e in es if e.get('event')=='factory_state'],[1,2,8,9,10])
        failure=next(e for e in es if e.get("event")=="factory_error_code" and e["value"])
        self.assertEqual(failure["value"],2);self.assertEqual(failure["pc"],0xd6dd)
        tone=next(e for e in es if e.get('event')=='buzzer_pwm');self.assertEqual(tone['period'],11454);self.assertEqual(tone['duty_ticks'],5727)
        after=es[es.index(tone)+1:];self.assertTrue(any(e.get('event')=='buzzer_off' and e['virtual_ms']>tone['virtual_ms'] for e in after))
        self.assertEqual(next(e for e in es if e.get('event')=='summary')['stop'],'factory_complete_stop')
    def test_factory_valid_synthetic_word_reaches_pressure_ng4(self):
        # Deliberately synthetic factory calibration fixture, never a real save.
        image=bytearray(b'\xff'*65536)
        image[0xffb7:0xffb9]=b'\x00\x00' # native record D8
        image[0xfffd:0xffff]=b'\x00\x00' # native record DC, packed check word
        es=self.native('debug','tick 200\nkey center down\ntick 100\nkey center up\ntick 5000\n',page='factory',saved=bytes(image))
        failure=next(e for e in es if e.get('event')=='factory_error_code' and e['value'])
        self.assertEqual(failure['value'],4);self.assertEqual(failure['pc'],0xd827)
        self.assertEqual([e['value'] for e in es if e.get('event')=='factory_state'],[1,2,3,8])
    def test_pair_reset_snapshot_restore(self):
        with tempfile.TemporaryDirectory(prefix='fitmeter-controls-test-') as td:
            image=Path(td)/'eeprom.bin'
            def run(operation):
                out=Path(td)/operation
                p=subprocess.run([sys.executable,str(ROOT/'meter_control.py'),operation,'--image',str(image),'--output',str(out)],capture_output=True,text=True,check=True,timeout=20)
                result=json.loads(p.stdout.splitlines()[-1]);self.assertTrue(result['passed']);return result
            paired=run('pair');self.assertEqual(paired['identity'],'112233445566778800');self.assertFalse(paired['full_game_initialization_complete'])
            registered=image.read_bytes()
            navigation=self.native('normal','tick 180\nkey center down\ntick 1200\nkey center up\ntick 180\nkey right down\ntick 180\nkey right up\ntick 180\nkey left down\ntick 180\nkey left up\ntick 180\nkey center down\ntick 180\nkey center up\ntick 200\n',saved=registered)
            self.assertEqual([e['value'] for e in navigation if e.get('event')=='normal_ui_mode'],[18,17,9,10,9,12])
            run('snapshot');reset=run('reset');self.assertEqual(reset['identity'],'ff'*9)
            restored=run('restore');self.assertEqual(restored['identity'],paired['identity']);self.assertEqual(image.read_bytes(),registered)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,default=BINARY);a,extra=p.parse_known_args();BINARY=a.binary.resolve();result=unittest.main(argv=[sys.argv[0],*extra],exit=False).result
    (ROOT/'results/board-ui-report.json').write_text(json.dumps({'tests_run':result.testsRun,'passed':result.wasSuccessful(),'binary':str(BINARY),'physical_hardware_used':False,'normal_registered_navigation':[18,17,9,10,9,12]},indent=2)+'\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
