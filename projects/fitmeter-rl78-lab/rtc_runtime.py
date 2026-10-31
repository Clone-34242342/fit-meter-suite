"""Persist the virtual clock separately from EEPROM, like powered clock RAM.
Native firmware still applies time and advances each minute. This file preserves
its displayed date/time across emulator process changes, with offline catch-up.
"""
import json,os,time
from datetime import datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
ZONE=ZoneInfo('America/New_York')
def load_clock(path,wall=None):
    wall=time.time() if wall is None else wall
    try:
        data=json.loads(Path(path).read_text());value=datetime.fromisoformat(data['meter_time'])
        return value+timedelta(seconds=max(0,wall-data['saved_at']))
    except (OSError,ValueError,KeyError,TypeError):return datetime.fromtimestamp(wall,ZONE).replace(tzinfo=None)
def save_clock(path,value,wall=None,source='native firmware'):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    data={'meter_time':value.replace(tzinfo=None).isoformat(timespec='milliseconds'),'saved_at':time.time() if wall is None else wall,'source':source,'timezone':'America/New_York'}
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,indent=2)+'\n');os.replace(temp,path)
