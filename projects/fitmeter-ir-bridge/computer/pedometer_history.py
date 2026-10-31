#!/usr/bin/env python3
"""Export the measured hourly PTM snapshot; no inferred minutes or intensity."""
import argparse,json,csv
from pathlib import Path
from datetime import datetime,timedelta
from bridge_client import rpc
def validate(source):
 if not source.get('available') or source.get('result')!=0:raise ValueError('3DS step snapshot unavailable or its latest read failed')
 hours=source.get('hourly_steps')
 if not isinstance(hours,list) or len(hours)!=24 or any(type(x)!=int or not 0<=x<=65535 for x in hours):raise ValueError('Expected 24 unsigned hourly counts')
 if sum(hours)!=source.get('today_steps'):raise ValueError('Hourly counts disagree with daily sum')
 return hours

def export(source,folder):
 hours=validate(source);date=(datetime(1900,1,1)+timedelta(days=source['day'])).date().isoformat();folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
 report={'source':'Nintendo 3DS PTM hourly history','console_date':date,'resolution':'one hour','minute_times_known':False,'running_or_intensity_known':False,'snapshot':source}
 (folder/'3ds-hourly-steps.json').write_text(json.dumps(report,indent=2)+'\n')
 with (folder/'3ds-hourly-steps.csv').open('w',newline='') as f:
  writer=csv.writer(f);writer.writerow(['console_date','hour_start','steps'])
  for h,count in enumerate(hours):writer.writerow([date,f'{h:02d}:00',count])
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args();response=rpc('pedometer_status')
 if not response.get('ok'):raise SystemExit(response.get('error','Bridge unavailable'))
 print(json.dumps(export(response['device'],a.output),indent=2))
