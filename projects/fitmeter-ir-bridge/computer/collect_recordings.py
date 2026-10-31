#!/usr/bin/env python3
"""Explicitly list/download SD passive captures. Never starts IR or sends meter data."""
import argparse,json,struct,hashlib
from pathlib import Path
from datetime import datetime
from bridge_client import rpc
from zoneinfo import ZoneInfo

def decode(data):
    if len(data)<16 or data[:4]!=b'FMR1':raise ValueError('Missing recording header (possibly interrupted save)')
    wall,baud=struct.unpack_from('!QI',data,4);pos=16;records=[];complete=False;dropped=None;duration=None
    while pos<len(data):
        if pos+12>len(data):raise ValueError('Truncated chunk header')
        us,size=struct.unpack_from('!QI',data,pos);pos+=12
        if size==0:
            if pos+4!=len(data):raise ValueError('Invalid completion footer')
            dropped=struct.unpack_from('!I',data,pos)[0];duration=us;complete=True;break
        if pos+size>len(data):raise ValueError('Truncated receive chunk')
        records.append({'at_us':us,'hex':data[pos:pos+size].hex()});pos+=size
    return {'format':'FMR1','start_device_wall_ms':wall,'baud_setting':baud,'complete':complete,'duration_us':duration,'dropped_bytes':dropped,'raw_bytes':sum(len(r['hex'])//2 for r in records),'chunks':records,'timestamp_kind':'3DS receive collection, not optical edge timing','physical_sync_success':'not established by a recording alone'}

def collect(output,api):
    output.mkdir(parents=True,exist_ok=False);after=0;summary=[]
    while True:
        result=rpc('recordings',api=api,after=after)
        if not result.get('ok'):raise RuntimeError(result)
        listing=result['recordings']
        for ident in listing['ids']:
            if listing['recording'] and ident==listing['capture_id']:continue
            data=bytearray()
            while True:
                chunk=rpc('recording_read',api=api,capture_id=ident,offset=len(data))
                if not chunk.get('ok'):raise RuntimeError(chunk)
                part=bytes.fromhex(chunk['hex']);data.extend(part)
                if len(data)>2*1024*1024:raise ValueError('Recording exceeds bounded size')
                if not part:break
            name=next((f['name'][:-4] for f in listing.get('files',[]) if f['id']==ident),f'capture-{ident:06d}');
            if '/' in name or '\\' in name:raise ValueError('Invalid capture filename')
            (output/(name+'.fmr')).write_bytes(data)
            try:report=decode(data)
            except ValueError as error:report={'complete':False,'error':str(error)}
            (output/(name+'.json')).write_text(json.dumps(report,indent=2)+'\n')
            summary.append({'capture_id':ident,'complete':report['complete'],'sha256':hashlib.sha256(data).hexdigest(),'raw_bytes':report.get('raw_bytes')})
        if not listing['ids']:break
        after=listing['next_after']
    (output/'collection.json').write_text(json.dumps(summary,indent=2)+'\n');return summary

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--api',default='http://127.0.0.1:33334');p.add_argument('--list',action='store_true');p.add_argument('--output',type=Path);a=p.parse_args()
    if a.list:print(json.dumps(rpc('recordings',api=a.api),indent=2));return
    output=a.output or Path(__file__).resolve().parents[1]/'captures'/('sd-recordings-'+datetime.now(ZoneInfo('America/New_York')).strftime('%Y%m%d-%H%M%S'))
    print(json.dumps({'directory':str(output),'recordings':collect(output,a.api)},indent=2))
if __name__=='__main__':main()
