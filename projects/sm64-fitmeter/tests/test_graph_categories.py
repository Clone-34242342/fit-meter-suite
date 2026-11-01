"""Wii U display categories, including elevation without walking ascent credit."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'fitmeter-rl78-lab'))
from activity_graph import graph_category,summarize_minutes
from sync_capture import decode_recent
class WiiUGraph(unittest.TestCase):
 def test_direction_does_not_override_low_activity_and_running_descent(self):
  self.assertEqual(graph_category(12),'light_activity')
  self.assertEqual(graph_category(13),'walking')
  self.assertEqual(graph_category(14),'ascending')
  self.assertEqual(graph_category(27),'descending')
  self.assertEqual(graph_category(7),'running')
  self.assertEqual(graph_category(255),'unavailable')
 def test_pressure_changes_do_not_all_count_as_climbed(self):
  rows=[{'native_activity_tag':t,'altitude_change_m':h,'mets':m} for t,h,m in [(0,100,1),(12,5,1.8),(15,3,3.5),(25,-2,3.5),(7,0,7)]]
  r=summarize_minutes(rows)
  self.assertEqual(r['pressure_derived_rise_m'],108)
  self.assertEqual(r['pressure_derived_fall_m'],2)
  self.assertEqual(r['wii_u_qualified_ascent_m'],3)
 def test_large_height_continuations_are_one_minute_not_many_steps(self):
  # Original 43C8 writes FA (+127) / FB (-120) continuations, exported reversed.
  data=bytes([5,250,250,137,251,251,3,0,255,255])
  self.assertEqual(decode_recent(data,'altitude')['values_newest_first'],[259,-250,0,0,0])
if __name__=='__main__':unittest.main()
