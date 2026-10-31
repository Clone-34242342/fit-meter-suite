#!/usr/bin/env python3
"""One bounded, explicitly requested sensor diagnostic test with wireless log retrieval."""
import argparse,json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from bridge_client import rpc

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--timeout-ms',type=int,default=60000)
    p.add_argument('--output',type=Path,default=Path(__file__).resolve().parent.parent/'captures');a=p.parse_args()
    if not 1000<=a.timeout_ms<=90000:p.error('timeout must be 1000..90000 milliseconds')
    a.output.mkdir(parents=True,exist_ok=True);stamp=datetime.now(ZoneInfo('America/New_York')).strftime('%Y%m%d-%H%M%S')
    before=rpc('status');version=before.get('device',{}).get('app_version','unknown')
    prefix=a.output/('sensor-v'+version+'-'+stamp)
    Path(str(prefix)+'.before.json').write_text(json.dumps(before,indent=2)+'\n')
    if not before.get('ok') or not before.get('online'):raise SystemExit('3DS is offline; no test started')
    if before['device'].get('music_mode'):raise SystemExit('Continuous music is active; no test started')
    print('Starting bounded sensor diagnostic; green/music marks the active window.',flush=True)
    try:result=rpc('sensor_debug',timeout_ms=a.timeout_ms)
    except Exception as error:result={'ok':False,'error':str(error)}
    Path(str(prefix)+'.json').write_text(json.dumps(result,indent=2)+'\n')
    for name in ('log','last_plan','status'):
        try:out=rpc(name)
        except Exception as error:out={'ok':False,'error':str(error)}
        Path(str(prefix)+'.'+name+'.json').write_text(json.dumps(out,indent=2)+'\n')
        if name=='log' and out.get('log'):Path(str(prefix)+'.checkpoints.txt').write_text(out['log'])
    print(json.dumps({'result':result,'saved_prefix':str(prefix)},indent=2),flush=True)
if __name__=='__main__':main()
