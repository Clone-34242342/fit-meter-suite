#!/usr/bin/env python3
"""Remove SD recordings before a time, saving verified PC copies first. No IR TX."""
import argparse,json,struct,zlib,hashlib
from pathlib import Path
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from bridge_client import rpc
from collect_recordings import decode
LOCAL=ZoneInfo('America/New_York')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--before',required=True,help='ISO date/time; defaults to America/New_York if no UTC offset');p.add_argument('--api',default='http://127.0.0.1:33334');p.add_argument('--output',type=Path);p.add_argument('--dry-run',action='store_true');a=p.parse_args()
    cutoff=datetime.fromisoformat(a.before)
    if cutoff.tzinfo is None:cutoff=cutoff.replace(tzinfo=LOCAL)
    out=a.output or Path(__file__).resolve().parents[1]/'captures'/('sd-prune-'+datetime.now(LOCAL).strftime('%Y%m%d-%H%M%S-%f'))
    after=0;removed=[]
    while True:
        r=rpc('recordings',api=a.api,after=after)
        if not r.get('ok'):raise RuntimeError(r)
        listing=r['recordings']
        if listing['recording']:raise RuntimeError('A recording is active; nothing further will be removed')
        for ident in listing['ids']:
            r=rpc('recording_read',api=a.api,capture_id=ident,offset=0)
            if not r.get('ok'):raise RuntimeError(r)
            data=bytearray.fromhex(r['hex'])
            if len(data)<16 or data[:4]!=b'FMR1':continue
            wall=struct.unpack_from('!Q',data,4)[0];started=datetime.fromtimestamp(wall/1000-2208988800,tz=timezone.utc)
            if started>=cutoff:continue
            item={'capture_id':ident,'started':started.astimezone(LOCAL).isoformat()}
            if a.dry_run:removed.append(item);continue
            while True:
                r=rpc('recording_read',api=a.api,capture_id=ident,offset=len(data))
                if not r.get('ok'):raise RuntimeError(r)
                part=bytes.fromhex(r['hex']);data.extend(part)
                if len(data)>2*1024*1024:raise ValueError('Capture exceeds bounded size')
                if not part:break
            decoded=decode(data)
            if not decoded['complete']:continue
            out.mkdir(parents=True,exist_ok=True)
            name=next((f['name'] for f in listing.get('files',[]) if f['id']==ident),f'capture-{ident:06d}.fmr')
            if '/' in name or '\\' in name:raise ValueError('Invalid capture filename')
            backup=out/name
            if backup.exists() and backup.read_bytes()!=data:raise ValueError('Backup filename collision')
            backup.write_bytes(data);assert backup.read_bytes()==data
            r=rpc('recording_delete',api=a.api,capture_id=ident,size=len(data),crc32=zlib.crc32(data))
            if not r.get('ok'):raise RuntimeError(r)
            item['sha256']=hashlib.sha256(data).hexdigest();removed.append(item)
            (out/'prune.json').write_text(json.dumps({'before':cutoff.isoformat(),'removed':removed},indent=2)+'\n')
        if not listing['ids']:break
        after=listing['next_after']
    print(json.dumps({'dry_run':a.dry_run,'before':cutoff.isoformat(),'pc_backup':str(out),'recordings':removed},indent=2))
if __name__=='__main__':main()
