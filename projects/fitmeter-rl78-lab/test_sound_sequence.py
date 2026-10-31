"""Original timer ISR must finish connecting tones instead of leaving PWM on."""
import json,unittest
from test_board_ui import BoardTests
from peripherals import pwm_pcm
class Tests(unittest.TestCase):
 def test_connecting_notes_stop_before_no_connection_screen(self):
  BoardTests.setUpClass()
  try:es=BoardTests().native('normal','tick 100\nkey center down\ntick 3400\nkey center up\n'+'tick 1000\n'*15,saved=BoardTests.registered)
  finally:BoardTests.tearDownClass()
  tones=[e for e in es if e['event'] in ('buzzer_pwm','buzzer_off')]
  self.assertGreater(sum(e['event']=='buzzer_pwm' for e in tones),5)
  self.assertEqual(tones[-1]['event'],'buzzer_off')
  for i,e in enumerate(tones):
   if e['event']=='buzzer_pwm':
    off=next(x for x in tones[i+1:] if x['event']=='buzzer_off')
    self.assertTrue(0<off['virtual_ms']-e['virtual_ms']<=250)
  self.assertTrue(any(e['event']=='native_tau06_interrupt' for e in es))
  self.assertEqual([e['value'] for e in es if e['event']=='normal_ui_mode'][-2:],[20,9])
  # Stopping PWM produces silence, independent of host audio hardware.
  pcm,_=pwm_pcm(0,.5,4800);self.assertEqual(pcm,bytes(9600))
  # RMW of TT0 at AD8 must stop only PWM channels0..2, never TAU06.
  stops=[e for e in es if e['event']=='tau06_control' and e['pc']==0xadf]
  self.assertEqual(stops,[])
if __name__=='__main__':unittest.main()
