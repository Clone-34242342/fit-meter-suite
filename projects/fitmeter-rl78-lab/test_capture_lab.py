"""Replay a real damaged recording and a complete-frame positive control."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from capture_lab import ROOT,DIAGNOSTICS,analyze,normalize,packet
class Tests(unittest.TestCase):
 def test_recorded_failure_and_complete_frame_control(self):
  capture=DIAGNOSTICS/'v1.56-review-20261030-193615/events.jsonl'
  before=hashlib.sha256(capture.read_bytes()).digest()
  with tempfile.TemporaryDirectory() as td:
   report=analyze(capture,Path(td),True);session=report['sessions'][1]
   hardware=session['return']['value'];native=session['raw_capture_replay']['summary']['bc']
   self.assertEqual(hardware,0xe4);self.assertEqual(native,hardware)
   self.assertTrue(session['additional_ack_in_control'])
   self.assertEqual(session['raw_capture_replay']['rejection_pcs'],[0xbcfa])
   self.assertEqual(session['donor_control']['rejection_pcs'],[])
   damaged=bytes.fromhex(session['damaged'][0]['hex'])
   self.assertIsNone(packet(damaged));self.assertEqual(normalize(damaged,19),damaged)
   self.assertIsNotNone(packet(bytes.fromhex(session['donor']['hex'])))
  self.assertEqual(hashlib.sha256(capture.read_bytes()).digest(),before)
if __name__=='__main__':unittest.main()
