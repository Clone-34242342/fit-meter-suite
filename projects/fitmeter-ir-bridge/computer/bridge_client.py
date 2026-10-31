#!/usr/bin/env python3
"""CLI and importable client for the bridge's local API."""
import argparse,json,urllib.request,zlib
from pathlib import Path
def rpc(op='status',api='http://127.0.0.1:33334',**params):
    req=urllib.request.Request(api+'/rpc',data=json.dumps({'op':op,**params}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=105) as r:return json.load(r)
def deploy(path,api='http://127.0.0.1:33334'):
    data=Path(path).read_bytes()
    if not data.startswith(b'3DSX') or not 32<=len(data)<=2097152:raise ValueError('Expected a bounded 3DSX application')
    out=rpc('update_begin',api=api,size=len(data),crc32=zlib.crc32(data))
    if not out.get('ok'):return out
    for i in range(0,len(data),4096):
        out=rpc('update_chunk',api=api,hex=data[i:i+4096].hex())
        if not out.get('ok'):return out
    return rpc('update_commit',api=api)
def upload_firmware(path,api='http://127.0.0.1:33334'):
    data=Path(path).read_bytes()
    if len(data)!=65536 or zlib.crc32(data)!=0xa732b424:raise ValueError('Expected the original Fit Meter firmware')
    out=rpc('firmware_begin',api=api,size=len(data),crc32=zlib.crc32(data))
    if not out.get('ok'):return out
    for i in range(0,len(data),4096):
        out=rpc('firmware_chunk',api=api,hex=data[i:i+4096].hex())
        if not out.get('ok'):return out
    return rpc('firmware_commit',api=api)
def main():
    p=argparse.ArgumentParser();p.add_argument('op',choices=['pedometer_status','status','tx','rx','txrx','baud','clear','stop','start','diagnostics','log','deploy','plan','handshake','sensor_debug','sniff','factory_reset','music','last_plan','emulator_status','emulator_log','crash_list'])
    p.add_argument('--hex',default='');p.add_argument('--timeout-ms',type=int,default=1000)
    p.add_argument('--max-bytes',type=int,default=4096);p.add_argument('--idle-ms',type=int,default=4)
    p.add_argument('--value',type=int,default=3);p.add_argument('--api',default='http://127.0.0.1:33334');p.add_argument('--file');a=p.parse_args()
    if a.op=='handshake':out=rpc('plan',api=a.api,timeout_ms=a.timeout_ms if a.timeout_ms!=1000 else 30000,target=4,reads=[])
    elif a.op in ('plan','sensor_debug','sniff','factory_reset'):out=rpc(a.op,api=a.api,timeout_ms=a.timeout_ms if a.timeout_ms!=1000 else 20000)
    elif a.op=='music':out=rpc('music',api=a.api,enabled=True)
    elif a.op=='deploy':
        if not a.file:p.error('deploy requires --file')
        out=deploy(a.file,api=a.api)
    else:out=rpc(a.op,api=a.api,hex=a.hex,timeout_ms=a.timeout_ms,max_bytes=a.max_bytes,idle_ms=a.idle_ms,value=a.value)
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
