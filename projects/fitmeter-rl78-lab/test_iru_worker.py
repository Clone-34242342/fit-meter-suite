"""Actual ARM send instructions, modeled UART calls; run with work/venv Python."""
import unittest
try:from iru_worker_lab import run
except ModuleNotFoundError:run=None
@unittest.skipIf(run is None,'unicorn is available in work/venv, not system Python')
class Tests(unittest.TestCase):
 def test_original_worker_retains_millisecond_blind_window(self):
  for n in (5,7,8,16,64):
   r=run(n);self.assertEqual(r['return_result'],0);self.assertEqual(r['bytes_written'],n)
   self.assertEqual(r['sleeps_ns'],[3333000]);self.assertGreater(r['after_last_stop_ns'],3000000)
 def test_short_sleep_can_finish_before_last_stop_bit(self):
  self.assertLess(run(7,'short-sleep')['after_last_stop_ns'],0)
 def test_temt_boundary_waits_for_shift_register_without_millisecond_sleep(self):
  for n in (5,7,8,16,64):
   r=run(n,'temt-poll');self.assertTrue(0<=r['after_last_stop_ns']<50000)
if __name__=='__main__':unittest.main()
