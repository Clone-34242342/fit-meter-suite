#!/usr/bin/env python3
"""Read-only, bounded collection of 3DS emulator status and IR logs.
Never starts a test or sends IR. Exact log ranges are fetched only outside IR;
raw tail snapshots are retained while the device buffers timing-critical logs.
"""
import argparse,json,time
from pathlib import Path
from datetime import datetime
from bridge_client import rpc

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--seconds',type=int,default=180);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 def save(name,value):(a.output/name).write_text(json.dumps(value,indent=2)+'\n')
 baseline=rpc('emulator_log_info');save('baseline-log-size.json',baseline)
 offset=int.from_bytes(bytes.fromhex(baseline.get('hex','00000000')),'big') if baseline.get('ok') else 0
 deadline=time.monotonic()+a.seconds;last=None;i=0;failures=0
 with (a.output/'observations.jsonl').open('a') as journal,(a.output/'events.jsonl').open('ab') as stream:
  while time.monotonic()<deadline:
   try:
    status=rpc('emulator_status');device=status.get('device',{})
    if not status.get('online'):failures+=1
    else:failures=0
    journal.write(json.dumps({'at':datetime.now().astimezone().isoformat(),'status':status})+'\n');journal.flush()
    key=(device.get('active'),device.get('ir_realtime'),device.get('tx_packets'),device.get('rx_packets'))
    if key!=last:print(json.dumps({'active':key[0],'IR':key[1],'TX':key[2],'RX':key[3]}),flush=True);last=key
    if device.get('active'):
     tail=rpc('emulator_log');save(f'tail-{i:04}.json',tail)
    if not device.get('ir_realtime') and status.get('online'):
     info=rpc('emulator_log_info')
     if info.get('ok'):
      size=int.from_bytes(bytes.fromhex(info['hex']),'big')
      if size<offset:journal.write(json.dumps({'event':'log_truncated','old_offset':offset,'new_size':size})+'\n');offset=0
      for _ in range(32):
       if offset>=size:break
       block=rpc('emulator_log_read',offset=offset)
       if not block.get('ok'):break
       data=bytes.fromhex(block['hex'])[:size-offset]
       if not data:break
       stream.write(data);stream.flush();offset+=len(data)
    i+=1
    if failures>=3:break
    time.sleep(2)
   except Exception as e:
    save('collector-error.json',{'error':str(e)});break
 save('collection-complete.json',{'last_offset':offset,'elapsed_limit_seconds':a.seconds,'transmitted_IR':False})
if __name__=='__main__':main()
