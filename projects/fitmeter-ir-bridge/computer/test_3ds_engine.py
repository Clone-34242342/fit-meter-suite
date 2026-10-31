"""Exercise the ported RL78 adapter with actual ROM bytes and no physical IR.

The fake driver only returns receive timeouts. Original firmware must debounce
center input, send advertisements, time out, return to normal, and enable its LCD.
"""
import json, subprocess, sys, tempfile, unittest, os
from pathlib import Path
BRIDGE=Path(__file__).resolve().parents[1]
LAB=BRIDGE.parent/'fitmeter-rl78-lab'
sys.path.insert(0,str(LAB))
from replay import DEFAULT_FIRMWARE
from peripherals import LCD
@unittest.skipUnless(DEFAULT_FIRMWARE.exists(),'Requires the user-supplied Fit Meter ROM')
class PortTest(unittest.TestCase):
 def test_native_buttons_lcd_and_ir_timeout(self):
  with tempfile.TemporaryDirectory() as directory:
   folder=Path(directory);binary=folder/'port-test';image=folder/'meter.bin'
   source=BRIDGE/'3ds/source/rl78'
   subprocess.run(['cc','-O2','-I'+str(BRIDGE/'3ds/source'),'-I'+str(source/'vendor'),str(BRIDGE/'tests/engine_adapter_smoke.c'),*[str(source/name) for name in ['engine.c','memory.c','cpu.c','rl78.c','rl78-decode.c']],'-o',str(binary)],check=True,capture_output=True)
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','setup','--eeprom-out',str(image),'--output',str(folder/'setup')],check=True,capture_output=True)
   # Feed the system's absolute daily total through the actual 3DS engine,
   # save using native ROM routine 4A0D, then read command 06 over the protocol.
   registered=folder/'registered.bin'
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','recorded-setup','--registration-manifest',str(LAB/'assets/little-mac/registration.json'),'--eeprom-out',str(registered),'--output',str(folder/'registered')],check=True,capture_output=True)
   def identity_and_portraits(path):
    values=[]
    for record in (*range(8),0x97):
     result=subprocess.run([str(LAB/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','record','--subcommand',str(record),'--eeprom-in',str(path)],check=True,capture_output=True,text=True)
     values.append(next(e['hex'] for e in map(json.loads,result.stdout.splitlines()) if e.get('event')=='native_record_readback'))
    return values
   original_assets=identity_and_portraits(registered)
   imported=folder/'imported.bin'
   for value in (12345,12345,65529,0):
    source_image=imported if imported.exists() else registered
    command=[str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(source_image),'--eeprom-out',str(folder/'next.bin'),'--clock','2026-10-30T18:25:00','--max-steps','1000000000000']
    run=subprocess.run(command,check=True,capture_output=True,text=True,timeout=20,env={**os.environ,'FM_SYSTEM_STEPS':str(value)})
    applied=[json.loads(line) for line in run.stdout.splitlines() if '"event":"system_steps_applied"' in line]
    self.assertLessEqual(len(applied),1,'Same absolute count must not be added every frame')
    (folder/'next.bin').replace(imported)
    out=folder/('read-'+str(value))
    subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','steps','--eeprom-in',str(imported),'--output',str(out)],check=True,capture_output=True,timeout=20)
    report=json.loads((out/'report.json').read_text())
    self.assertEqual(report['connect_result'],0)
    self.assertEqual(int(report['operations'][0]['hex'][:4],16),value)
    self.assertEqual(identity_and_portraits(imported),original_assets,'Import must preserve identity and all eight Mii banks')
   result=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T18:25:00','--max-steps','1000000000000'],check=True,capture_output=True,text=True,timeout=20)
   events=[json.loads(line) for line in result.stdout.splitlines()];lcd=LCD();native_on=False;peak_visible=0
   for event in events:
    if event['event']=='lcd_bus':
     lcd.transfer(event['data'],bytes.fromhex(event['hex']));native_on|=lcd.enabled
     if lcd.enabled:peak_visible=max(peak_visible,sum(v!=0 for v in lcd.pixels()))
   self.assertTrue(native_on,'LCD must turn on through a firmware command')
   self.assertGreater(peak_visible,100,'Must produce visible pixels while the LCD is on, before normal sleep clears it')
   modes=[e['value'] for e in events if e['event']=='normal_ui_mode']
   self.assertIn(19,modes);self.assertIn(20,modes)
   summary=events[-1];self.assertGreater(summary['tx_count'],1);self.assertEqual(summary['stop'],'emulation_toggled_off')
   self.assertTrue(any(e['event']=='buzzer_pwm' for e in events))
   callbacks=[e for e in events if e['event']=='audio_callback']
   self.assertTrue(callbacks);self.assertEqual(callbacks[-1]['period'],0,'Native sequencer must silence the actual audio callback')
   tones=[e for e in events if e['event'] in ('buzzer_pwm','buzzer_off')]
   self.assertEqual(tones[-1]['event'],'buzzer_off')
   for i,e in enumerate(tones):
    if e['event']=='buzzer_pwm':
     off=next(x for x in tones[i+1:] if x['event']=='buzzer_off')
     self.assertTrue(0<off['virtual_ms']-e['virtual_ms']<=250)
   self.assertTrue(any(e['event']=='native_tau06_interrupt' for e in events))
   modes_ir=[e['enabled'] for e in events if e['event']=='ir_clock']
   self.assertIn(1,modes_ir);self.assertEqual(modes_ir[-1],0)
   connecting=next(e for e in events if e['event']=='normal_ui_mode' and e['value']==19)
   failure=next(e for e in events if e['event']=='normal_ui_mode' and e['value']==20)
   self.assertLess(failure['virtual_ms']-connecting['virtual_ms'],10000)
   advert=next(e for e in events if e['event']=='ir_clock' and e['enabled'])
   timeout_return=next(e for e in events if e['event']=='session_return' and e['value']==0xe1)
   self.assertGreaterEqual(timeout_return['virtual_ms']-advert['virtual_ms'],2990)
   self.assertLess(timeout_return['virtual_ms']-advert['virtual_ms'],3020)
   # The native ISR polls buttons every third 64 Hz interval; a >1s hold
   # wakes the device, then another 32 polls starts connecting.
   first_hold=next(e for e in events if e['event']=='firmware_ui_event' and e['value']==4)
   self.assertGreater(first_hold['virtual_ms'],1000)
   self.assertLess(first_hold['virtual_ms'],1400)
   self.assertGreater(connecting['virtual_ms'],2500)
   self.assertLess(connecting['virtual_ms'],3100)
   # Run beyond a full minute: exercise actual native minute ISR/math and
   # verify rates from executed ROM callbacks, without injected button/IR data.
   timing=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T18:25:00','--max-steps','1000000000000'],check=True,capture_output=True,text=True,timeout=20,env={**os.environ,'FM_TIMING_ONLY':'1'})
   timed=[json.loads(line) for line in timing.stdout.splitlines()]
   polls=[e['virtual_ms'] for e in timed if e['event']=='native_button_sample']
   self.assertGreater(len(polls),1300)
   self.assertTrue(all(b-a in (46,47) for a,b in zip(polls,polls[1:])))
   minutes=[e for e in timed if e['event']=='native_clock_minute']
   self.assertEqual(len(minutes),1)
   self.assertEqual(minutes[0]['value'],26)
   self.assertLess(abs(minutes[0]['virtual_ms']-60150),47)
   animation=[e['virtual_ms'] for e in timed if e['event']=='native_animation_phase' and e['value']==43]
   self.assertGreater(len(animation),20)
   for a,b in zip(animation,animation[1:]):
    # Startup and the original minute handler explicitly reset the phase.
    if a==0 or b==minutes[0]['virtual_ms']:continue
    self.assertIn(b-a,(2015,2016))
   # HOME/stop must be able to cancel while original firmware waits for IR.
   cancelled=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T18:25:00','--max-steps','1000000000000'],check=True,capture_output=True,text=True,timeout=20,env={**os.environ,'FM_CANCEL_RX':'1'})
   ended=[json.loads(line) for line in cancelled.stdout.splitlines()]
   self.assertEqual(ended[-1]['stop'],'emulation_toggled_off')
   self.assertLess(ended[-1]['steps'],3000000)
   # A dropped hardware send must permit the native failure/timeout UI to run.
   failed=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T18:25:00','--max-steps','1000000000000'],check=True,capture_output=True,text=True,timeout=20,env={**os.environ,'FM_FAIL_TX':'1'})
   failed_events=[json.loads(line) for line in failed.stdout.splitlines()]
   self.assertTrue(any(e['event']=='physical_ir_send_failed_await_native_timeout' for e in failed_events))
   self.assertTrue(any(e['event']=='normal_ui_mode' and e['value']==20 for e in failed_events))
   self.assertEqual(failed_events[-1]['stop'],'emulation_toggled_off')

class FactorySnapshotTest(unittest.TestCase):
 def test_erased_save_uses_native_registration_and_returns_after_timeout(self):
  if not DEFAULT_FIRMWARE.exists():self.skipTest('Requires original firmware')
  with tempfile.TemporaryDirectory() as directory:
   folder=Path(directory);binary=folder/'port-test';image=folder/'factory.bin';image.write_bytes(b'\xff'*65536)
   source=BRIDGE/'3ds/source/rl78'
   subprocess.run(['cc','-O2','-I'+str(BRIDGE/'3ds/source'),'-I'+str(source/'vendor'),str(BRIDGE/'tests/engine_adapter_smoke.c'),*[str(source/name) for name in ['engine.c','memory.c','cpu.c','rl78.c','rl78-decode.c']],'-o',str(binary)],check=True,capture_output=True)
   result=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T18:25:00','--max-steps','1000000000000'],check=True,capture_output=True,text=True,timeout=20,env={**os.environ,'FM_FACTORY':'1'})
   events=[json.loads(line) for line in result.stdout.splitlines()];modes=[e['value'] for e in events if e['event']=='normal_ui_mode']
   lcd=LCD()
   for e in events:
    if e['event']=='lcd_bus':lcd.transfer(e['data'],bytes.fromhex(e['hex']))
   self.assertTrue(lcd.enabled);self.assertGreater(sum(x!=0 for x in lcd.pixels()),100)
   self.assertEqual(modes[0],2);self.assertIn(3,modes);self.assertIn(4,modes);self.assertEqual(modes[-1],2)
   self.assertGreater(sum(e['event']=='captured_ir_transmit' for e in events),1)
   self.assertFalse(any(e['event']=='buzzer_pwm' for e in events),'Factory connect must not play erased sound banks')
   self.assertFalse(any(e['event']=='normal_ui_mode' and e['value']==19 for e in events))
   self.assertEqual(events[-1]['stop'],'emulation_toggled_off')

if __name__=='__main__':unittest.main()
