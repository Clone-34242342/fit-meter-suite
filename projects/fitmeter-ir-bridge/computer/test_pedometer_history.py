import unittest,tempfile,json,csv
from pathlib import Path
from pedometer_history import export,validate
class HourlyHistory(unittest.TestCase):
 def test_exact_hourly_export(self):
  hours=[0]*24;hours[1]=10;hours[17]=600
  source={'available':True,'result':0,'hourly_steps':hours,'today_steps':610,'day':46324}
  with tempfile.TemporaryDirectory() as td:
   result=export(source,td);self.assertEqual(result['console_date'],'2026-10-31');self.assertFalse(result['minute_times_known'])
   self.assertEqual(json.loads((Path(td)/'3ds-hourly-steps.json').read_text())['snapshot']['hourly_steps'],hours)
   with (Path(td)/'3ds-hourly-steps.csv').open() as f:rows=list(csv.reader(f))
   self.assertEqual(rows[2],['2026-10-31','01:00','10']);self.assertEqual(rows[18],['2026-10-31','17:00','600'])
 def test_invalid_or_inconsistent_snapshot(self):
  for source in [dict(available=False),dict(available=True,result=0,hourly_steps=[1]*24,today_steps=23),dict(available=True,result=0,hourly_steps=[-1]*24,today_steps=-24)]:
   with self.assertRaises(ValueError):validate(source)
