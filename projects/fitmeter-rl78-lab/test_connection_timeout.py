"""Center-hold connection must leave Connecting via original timeout/UI code."""
import subprocess,sys,tempfile,json,unittest
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE
class Tests(unittest.TestCase):
 def test_native_connection_timeout_returns_to_normal_screen(self):
  with tempfile.TemporaryDirectory() as td:
   td=Path(td);blank=td/'blank';blank.write_bytes(b'\xff'*65536);image=td/'meter.bin'
   subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode','setup','--eeprom-in',str(blank),'--eeprom-out',str(image),'--output',str(td/'setup')],capture_output=True,text=True,check=True,timeout=30)
   commands='tick 100\nkey center down\ntick 3400\nkey center up\n'+'tick 10000\n'*4+'quit\n'
   r=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(image),'--clock','2026-10-30T18:10:00','--max-steps','8000000'],input=commands,text=True,capture_output=True,check=True,timeout=20)
   events=list(map(json.loads,r.stdout.splitlines()));modes=[e for e in events if e['event']=='normal_ui_mode']
   connecting=next(e for e in modes if e['value']==19);failure=next(e for e in modes if e['value']==20);normal=next((e for e in modes if e['value']<17 and e['virtual_ms']>failure['virtual_ms']),None)
   if normal is None:print('Modes:',[(e['virtual_ms'],e['value']) for e in modes], 'Stop:',events[-1]['stop'])
   self.assertIsNotNone(normal)
   session=next(e for e in events if e['event']=='session_return');self.assertEqual(session['value'],0xe1)
   self.assertGreater(sum(e['event']=='captured_ir_transmit' for e in events),1);self.assertGreater(sum(e['event']=='native_ir_deadline_interrupt' for e in events),0)
   self.assertGreater(failure['virtual_ms'],connecting['virtual_ms']);self.assertLess(normal['virtual_ms']-connecting['virtual_ms'],15000)
   self.assertTrue(any(e['event']=='buzzer_pwm' for e in events))
   self.assertEqual([e['event'] for e in events if e['event'] in ('buzzer_pwm','buzzer_off')][-1],'buzzer_off')
   self.assertEqual(events[-1]['stop'],'debugger_closed')
   report={'passed':True,'connecting_ms':connecting['virtual_ms'],'native_no_connection_ms':session['virtual_ms'],'failure_screen_ms':failure['virtual_ms'],'normal_screen_ms':normal['virtual_ms'],'native_timer_and_ir_dispatch':True,'physical_timing_calibrated':False}
   (ROOT/'results/connection-timeout-report.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':unittest.main()
