"""A bit-level hypothesis must match the actual damaged delivery exactly."""
import tempfile,unittest
from pathlib import Path
from uart_turnaround_lab import study,uart_receive
class Tests(unittest.TestCase):
 def test_capture_and_original_rom_failure(self):
  with tempfile.TemporaryDirectory() as td:r=study(Path(td))
  self.assertTrue(r['exact_all_bytes_match'])
  self.assertEqual((r['source_length'],r['received_length']),(328,325))
  self.assertEqual(r['enable_after_start_bits'],25)
  self.assertEqual(r['native_late_return'],0xe4)
  self.assertEqual(r['native_rejection_pcs'],[0xbcfa])
  self.assertTrue(r['early_enable_adds_ack'])
  self.assertFalse(r['physical_fix_proven'])
 def test_early_enable_keeps_every_byte_and_stop_bit(self):
  source=bytes(range(256));actual,errors=uart_receive(source,0)
  self.assertEqual(actual,source);self.assertEqual(errors,[])
if __name__=='__main__':unittest.main()
